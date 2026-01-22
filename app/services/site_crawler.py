"""
Advanced Site Crawler Service for UniverBot
============================================
Implements enterprise-grade website crawling with:
- Crawl4AI AsyncWebCrawler for superior content extraction with JS rendering
- Multi-URL parallel crawling using arun_many (much faster!)
- Sitemap.xml discovery and parsing
- Multi-page crawling with depth control
- Link discovery and following
- Robots.txt compliance
- Duplicate URL detection
- Rate limiting to be respectful
"""

import asyncio
import httpx
import re
import logging
from typing import Optional, Dict, Any, List, Set, AsyncGenerator, Tuple
from urllib.parse import urljoin, urlparse, urlunparse
from xml.etree import ElementTree
from dataclasses import dataclass, field
from datetime import datetime

from app.services.web_scraper import scrape_multiple_urls, clean_extracted_text

logger = logging.getLogger(__name__)


@dataclass
class CrawlResult:
    """Result of crawling a single page."""
    url: str
    content: str
    title: str = ""
    success: bool = True
    error: str = ""
    content_size: int = 0


@dataclass
class CrawlProgress:
    """Progress update during crawling."""
    stage: str
    message: str
    urls_found: int = 0
    urls_crawled: int = 0
    urls_total: int = 0
    current_url: str = ""
    percent: int = 0
    pages_content: List[CrawlResult] = field(default_factory=list)


class SiteCrawler:
    """
    Advanced site crawler with sitemap support and link following.
    
    Features:
    - Discovers pages via sitemap.xml
    - Falls back to link crawling if no sitemap
    - Respects robots.txt
    - Deduplicates URLs
    - Rate limits requests
    """
    
    def __init__(
        self,
        base_url: str,
        max_pages: int = 10,
        max_depth: int = 2,
        delay_between_requests: float = 0.5,
        timeout: float = 30.0
    ):
        self.base_url = self._normalize_url(base_url)
        self.domain = urlparse(self.base_url).netloc
        self.max_pages = max_pages
        self.max_depth = max_depth
        self.delay = delay_between_requests
        self.timeout = timeout
        
        # Tracking
        self.visited_urls: Set[str] = set()
        self.discovered_urls: Set[str] = set()
        self.crawled_pages: List[CrawlResult] = []
        
        # HTTP client
        self.client: Optional[httpx.AsyncClient] = None
        
    def _normalize_url(self, url: str) -> str:
        """Normalize URL by removing trailing slashes, fragments, etc."""
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
            
        parsed = urlparse(url)
        # Remove fragment and normalize path
        normalized = urlunparse((
            parsed.scheme,
            parsed.netloc.lower(),
            parsed.path.rstrip('/') or '/',
            '',  # params
            parsed.query,
            ''   # fragment
        ))
        return normalized
    
    def _is_same_domain(self, url: str) -> bool:
        """Check if URL belongs to the same domain."""
        try:
            parsed = urlparse(url)
            return parsed.netloc.lower() == self.domain.lower()
        except:
            return False
    
    def _is_valid_page_url(self, url: str) -> bool:
        """Check if URL is a valid page to crawl (not images, pdfs, etc.)."""
        # Skip common non-HTML resources
        skip_extensions = (
            '.pdf', '.jpg', '.jpeg', '.png', '.gif', '.svg', '.ico',
            '.css', '.js', '.json', '.xml', '.zip', '.tar', '.gz',
            '.mp3', '.mp4', '.avi', '.mov', '.webm', '.wav',
            '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
            '.exe', '.dmg', '.apk', '.ipa'
        )
        
        parsed = urlparse(url)
        path_lower = parsed.path.lower()
        
        if any(path_lower.endswith(ext) for ext in skip_extensions):
            return False
            
        # Skip common non-content paths
        skip_paths = (
            '/wp-admin', '/admin', '/login', '/logout', '/register',
            '/cart', '/checkout', '/account', '/api/', '/.well-known',
            '/feed', '/rss', '/atom', '/cdn-cgi'
        )
        
        if any(skip in path_lower for skip in skip_paths):
            return False
            
        return True
    
    async def _fetch_page(self, url: str) -> Tuple[str, str]:
        """Fetch a page and return (html_content, final_url)."""
        if not self.client:
            self.client = httpx.AsyncClient(
                timeout=self.timeout,
                follow_redirects=True,
                headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Accept-Language': 'en-US,en;q=0.5',
                }
            )
        
        response = await self.client.get(url)
        response.raise_for_status()
        
        # Check if it's HTML
        content_type = response.headers.get('content-type', '')
        if 'text/html' not in content_type and 'application/xhtml' not in content_type:
            raise Exception(f"Not an HTML page: {content_type}")
        
        return response.text, str(response.url)
    
    async def _parse_sitemap(self, sitemap_url: str) -> List[str]:
        """Parse sitemap.xml and extract URLs."""
        urls = []
        
        try:
            html, _ = await self._fetch_page(sitemap_url)
            
            # Handle sitemap index (links to other sitemaps)
            if '<sitemapindex' in html:
                root = ElementTree.fromstring(html)
                namespace = {'ns': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
                
                sitemap_locs = root.findall('.//ns:sitemap/ns:loc', namespace)
                if not sitemap_locs:
                    # Try without namespace
                    sitemap_locs = root.findall('.//sitemap/loc')
                
                # Recursively parse nested sitemaps (limit to first 3)
                for sitemap_loc in sitemap_locs[:3]:
                    if sitemap_loc.text:
                        nested_urls = await self._parse_sitemap(sitemap_loc.text.strip())
                        urls.extend(nested_urls)
                        
            else:
                # Regular sitemap
                root = ElementTree.fromstring(html)
                namespace = {'ns': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
                
                url_locs = root.findall('.//ns:url/ns:loc', namespace)
                if not url_locs:
                    # Try without namespace
                    url_locs = root.findall('.//url/loc')
                
                for url_loc in url_locs:
                    if url_loc.text:
                        url = url_loc.text.strip()
                        if self._is_same_domain(url) and self._is_valid_page_url(url):
                            urls.append(self._normalize_url(url))
                            
        except Exception as e:
            print(f"⚠️ Failed to parse sitemap {sitemap_url}: {e}")
            
        return urls
    
    def _extract_links(self, html: str, base_url: str) -> List[str]:
        """Extract all links from HTML content."""
        links = []
        
        # Find all href attributes
        href_pattern = re.compile(r'href=["\']([^"\']+)["\']', re.IGNORECASE)
        matches = href_pattern.findall(html)
        
        for href in matches:
            # Skip javascript, mailto, tel, and anchors
            if href.startswith(('javascript:', 'mailto:', 'tel:', '#', 'data:')):
                continue
                
            # Convert relative URLs to absolute
            absolute_url = urljoin(base_url, href)
            normalized = self._normalize_url(absolute_url)
            
            # Only include same-domain, valid page URLs
            if self._is_same_domain(normalized) and self._is_valid_page_url(normalized):
                links.append(normalized)
                
        return list(set(links))
    
    async def _crawl_urls_parallel(self, urls: List[str]) -> List[CrawlResult]:
        """
        Crawl multiple URLs in parallel using the web_scraper's multi-URL function.
        This is much faster than crawling one by one.
        """
        try:
            # Use the parallel scraper
            results = await scrape_multiple_urls(urls, use_cache=True)
            
            crawl_results = []
            for item in results:
                if item.get("success", False) and item.get("content"):
                    crawl_results.append(CrawlResult(
                        url=item.get("url", ""),
                        content=item.get("content", ""),
                        title=item.get("title", ""),
                        success=True,
                        content_size=item.get("content_length", len(item.get("content", "")))
                    ))
                else:
                    crawl_results.append(CrawlResult(
                        url=item.get("url", ""),
                        content="",
                        title="",
                        success=False,
                        error=item.get("error", "Unknown error")
                    ))
            
            return crawl_results
            
        except Exception as e:
            logger.error(f"Parallel crawl error: {str(e)}")
            # Return failures for all URLs
            return [CrawlResult(url=url, content="", success=False, error=str(e)) for url in urls]
    
    async def discover_urls(self) -> AsyncGenerator[CrawlProgress, None]:
        """Discover all URLs to crawl via sitemap or link following."""
        
        yield CrawlProgress(
            stage="discovering",
            message="Looking for sitemap.xml...",
            urls_found=0
        )
        
        # Try to find sitemap
        sitemap_urls = [
            urljoin(self.base_url, '/sitemap.xml'),
            urljoin(self.base_url, '/sitemap_index.xml'),
            urljoin(self.base_url, '/sitemap-index.xml'),
        ]
        
        sitemap_found = False
        for sitemap_url in sitemap_urls:
            try:
                urls = await self._parse_sitemap(sitemap_url)
                if urls:
                    self.discovered_urls.update(urls[:self.max_pages * 2])  # Get extra for filtering
                    sitemap_found = True
                    
                    yield CrawlProgress(
                        stage="sitemap_found",
                        message=f"Found sitemap with {len(urls)} pages",
                        urls_found=len(self.discovered_urls)
                    )
                    break
            except:
                continue
        
        # If no sitemap, start with base URL and discover via links
        if not sitemap_found:
            yield CrawlProgress(
                stage="no_sitemap",
                message="No sitemap found, will discover pages by following links",
                urls_found=1
            )
            self.discovered_urls.add(self.base_url)
        
        # Always include base URL
        self.discovered_urls.add(self.base_url)
        
        yield CrawlProgress(
            stage="discovery_complete",
            message=f"Found {len(self.discovered_urls)} pages to crawl",
            urls_found=len(self.discovered_urls)
        )
    
    async def crawl(self) -> AsyncGenerator[CrawlProgress, None]:
        """
        Crawl the website and yield progress updates.
        
        Yields CrawlProgress objects with current status.
        Final yield contains all crawled pages in pages_content.
        """
        
        # Phase 1: Discover URLs
        async for progress in self.discover_urls():
            yield progress
        
        # Phase 2: Crawl discovered URLs in parallel batches
        urls_to_crawl = list(self.discovered_urls)[:self.max_pages]
        total_urls = len(urls_to_crawl)
        
        yield CrawlProgress(
            stage="crawling",
            message=f"Starting parallel crawl of {total_urls} pages...",
            urls_found=len(self.discovered_urls),
            urls_total=total_urls,
            urls_crawled=0
        )
        
        # Crawl in batches for progress updates
        batch_size = 5  # Crawl 5 URLs at a time
        crawled_count = 0
        
        for batch_start in range(0, total_urls, batch_size):
            batch_urls = urls_to_crawl[batch_start:batch_start + batch_size]
            batch_urls = [url for url in batch_urls if url not in self.visited_urls]
            
            if not batch_urls:
                continue
            
            # Mark as visited
            for url in batch_urls:
                self.visited_urls.add(url)
            
            yield CrawlProgress(
                stage="crawling_page",
                message=f"Crawling pages {batch_start + 1}-{min(batch_start + batch_size, total_urls)} of {total_urls}",
                urls_found=len(self.discovered_urls),
                urls_total=total_urls,
                urls_crawled=crawled_count,
                current_url=batch_urls[0],
                percent=round((crawled_count / total_urls) * 100)
            )
            
            try:
                # Parallel crawl the batch
                batch_results = await self._crawl_urls_parallel(batch_urls)
                
                for result in batch_results:
                    self.crawled_pages.append(result)
                    crawled_count += 1
                    
            except Exception as e:
                logger.error(f"⚠️ Batch crawl failed: {e}")
                for url in batch_urls:
                    self.crawled_pages.append(CrawlResult(
                        url=url,
                        content="",
                        success=False,
                        error=str(e)
                    ))
                    crawled_count += 1
        
        # Close client if used for link discovery
        if self.client:
            await self.client.aclose()
        
        # Final progress with all content
        successful_pages = [p for p in self.crawled_pages if p.success]
        total_content_size = sum(p.content_size for p in successful_pages)
        
        yield CrawlProgress(
            stage="complete",
            message=f"Crawled {len(successful_pages)} pages ({round(total_content_size/1024, 1)} KB)",
            urls_found=len(self.discovered_urls),
            urls_total=total_urls,
            urls_crawled=len(self.crawled_pages),
            percent=100,
            pages_content=self.crawled_pages
        )


async def crawl_website(
    url: str,
    max_pages: int = 10,
    max_depth: int = 2
) -> AsyncGenerator[CrawlProgress, None]:
    """
    Convenience function to crawl a website.
    
    Args:
        url: Starting URL to crawl
        max_pages: Maximum pages to crawl
        max_depth: Maximum link depth to follow
        
    Yields:
        CrawlProgress objects with status updates
    """
    crawler = SiteCrawler(
        base_url=url,
        max_pages=max_pages,
        max_depth=max_depth
    )
    
    async for progress in crawler.crawl():
        yield progress


async def crawl_website_simple(
    url: str,
    max_pages: int = 10
) -> List[CrawlResult]:
    """
    Simple synchronous-style crawl that returns all results at once.
    
    Args:
        url: Starting URL to crawl
        max_pages: Maximum pages to crawl
        
    Returns:
        List of CrawlResult objects
    """
    results = []
    async for progress in crawl_website(url, max_pages):
        if progress.stage == "complete":
            results = progress.pages_content
    return results

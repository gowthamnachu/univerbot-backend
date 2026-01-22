#!/usr/bin/env python
"""
Advanced Crawl4AI Worker Script
================================
Runs in a separate process to bypass Windows event loop limitations.

Features:
- Single URL crawling with Fit Markdown (clean content)
- Multi-URL parallel crawling with arun_many
- Stealth mode for anti-bot protection
- Caching support
- Content filtering

Usage:
  Single URL:   python _crawl4ai_worker.py <url>
  Multi-URL:    python _crawl4ai_worker.py --multi <url1> <url2> ...
  With cache:   python _crawl4ai_worker.py --cache <url>

Output: JSON with results
"""

import asyncio
import json
import sys
import re
import os

# Suppress verbose output from Crawl4AI
os.environ["CRAWL4AI_VERBOSE"] = "false"


def clean_text(text: str) -> str:
    """Clean and normalize text content."""
    if not text:
        return ""
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def get_browser_config():
    """Get browser configuration with stealth settings for JS-heavy sites."""
    from crawl4ai import BrowserConfig
    
    return BrowserConfig(
        browser_type="chromium",
        headless=True,
        verbose=False,
        # Enable magic mode for better compatibility
        use_managed_browser=True,
        # Stealth mode settings for React/Vue/Angular sites
        extra_args=[
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--disable-blink-features=AutomationControlled",
            "--disable-infobars",
            "--disable-extensions",
            "--disable-plugins",
            "--disable-default-apps",
            "--disable-web-security",  # Help with CORS on SPAs
            "--disable-features=IsolateOrigins,site-per-process",  # Help with iframe content
            "--window-size=1920,1080",  # Full desktop resolution
        ],
        # Realistic user agent
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )


def get_crawler_config(use_cache: bool = False, wait_for_js: bool = True):
    """
    Get crawler configuration optimized for JavaScript-heavy sites.
    Extracts all content: buttons, links, headings, paragraphs, etc.
    """
    from crawl4ai import CrawlerRunConfig, CacheMode
    
    # JavaScript to wait for content and scroll page
    js_code = """
    // Wait for React/Next.js hydration
    await new Promise(r => setTimeout(r, 3000));
    
    // Scroll to load lazy content
    const scrollHeight = document.body.scrollHeight;
    const scrollStep = Math.min(scrollHeight / 5, 500);
    for (let i = 0; i < scrollHeight; i += scrollStep) {
        window.scrollTo(0, i);
        await new Promise(r => setTimeout(r, 200));
    }
    window.scrollTo(0, 0);
    
    // Final wait for any triggered content
    await new Promise(r => setTimeout(r, 2000));
    """
    
    return CrawlerRunConfig(
        # Magic mode for better extraction
        magic=True,
        
        # Cache settings
        cache_mode=CacheMode.ENABLED if use_cache else CacheMode.BYPASS,
        
        # Capture ALL content - buttons, links, headings, paragraphs
        word_count_threshold=1,  # Capture everything
        remove_overlay_elements=False,  # Keep all elements
        excluded_tags=['script', 'style', 'noscript'],  # Only remove non-content tags
        
        # Wait for JavaScript to fully load
        wait_until="networkidle",  # Wait for network activity to stop
        page_timeout=60000,  # 60 seconds timeout for slow sites
        delay_before_return_html=10.0,  # Wait 10 seconds for JS to execute
        
        # Process all content
        process_iframes=False,  # Avoid errors
        remove_forms=False,  # Keep form buttons
        
        # Execute JavaScript for dynamic content
        js_code=js_code if wait_for_js else None,
        scan_full_page=True,  # Scan entire page
    )


def extract_content(result) -> str:
    """
    Extract complete page content (everything except ads) from crawl result.
    Includes navigation, headers, footers, main content - the entire page.
    """
    content = ""
    
    # Try multiple content sources in order of preference
    if result.markdown:
        # 1. Try raw_markdown first (FULL page as markdown - includes everything)
        if hasattr(result.markdown, 'raw_markdown') and result.markdown.raw_markdown:
            content = result.markdown.raw_markdown
        
        # 2. Try markdown as string
        if not content or len(content) < 100:
            md_str = str(result.markdown)
            if md_str and len(md_str) > len(content):
                content = md_str
        
        # 3. Try fit_markdown as last resort (main content only)
        if (not content or len(content) < 100) and hasattr(result.markdown, 'fit_markdown') and result.markdown.fit_markdown:
            content = result.markdown.fit_markdown
    
    # 4. Fallback to cleaned_html
    if not content or len(content) < 100:
        if result.cleaned_html and len(result.cleaned_html) > len(content):
            content = result.cleaned_html
    
    # 5. Last resort: raw HTML (strip tags)
    if not content or len(content) < 50:
        if result.html:
            import re
            # Simple HTML tag removal
            text = re.sub(r'<script[^>]*>.*?</script>', '', result.html, flags=re.DOTALL | re.IGNORECASE)
            text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.IGNORECASE)
            text = re.sub(r'<[^>]+>', ' ', text)
            text = re.sub(r'\s+', ' ', text)
            if len(text) > len(content):
                content = text
    
    return clean_text(content)


async def crawl_single(url: str, use_cache: bool = False, max_retries: int = 2) -> dict:
    """Crawl a single URL with robust error handling and fallbacks.
    
    Tries progressively simpler methods if complex parsing fails.
    """
    last_error = None
    
    for attempt in range(max_retries + 1):
        try:
            from crawl4ai import AsyncWebCrawler
            
            browser_config = get_browser_config()
            crawler_config = get_crawler_config(use_cache)
            
            async with AsyncWebCrawler(config=browser_config) as crawler:
                result = await crawler.arun(url=url, config=crawler_config)
                
                # If crawl succeeded, try to extract content
                if result.success:
                    content = extract_content(result)
                    
                    if content and len(content) >= 50:
                        return {
                            "content": content,
                            "error": None,
                            "url": url,
                            "title": result.metadata.get("title", "") if result.metadata else "",
                            "content_length": len(content)
                        }
                    else:
                        last_error = f"Content too short: {len(content) if content else 0} chars"
                else:
                    last_error = result.error_message or "Crawl failed"
                
                # On first failure, try again with even simpler config
                if attempt == 0:
                    print(f"⚠️ First attempt failed ({last_error}), trying with minimal config...")
                    # Retry with minimal config on next iteration
                    crawler_config = get_crawler_config(use_cache, wait_for_js=False)
                    continue
                    
        except Exception as e:
            import traceback
            last_error = f"{str(e)}\n{traceback.format_exc()}"
            print(f"❌ Crawl attempt {attempt + 1} failed: {e}")
            
        if attempt < max_retries:
            await asyncio.sleep(1)
    
    return {"content": None, "error": last_error or "Max retries exceeded"}


async def crawl_multiple(urls: list, use_cache: bool = True) -> dict:
    """
    Crawl multiple URLs efficiently in one browser session.
    Uses sequential crawling within one browser (still faster than separate processes).
    """
    try:
        from crawl4ai import AsyncWebCrawler
        
        browser_config = get_browser_config()
        crawler_config = get_crawler_config(use_cache)
        
        results_list = []
        errors = []
        
        async with AsyncWebCrawler(config=browser_config) as crawler:
            # Crawl each URL in the same browser session
            for url in urls:
                try:
                    result = await crawler.arun(url=url, config=crawler_config)
                    
                    if not result.success:
                        errors.append({
                            "url": url,
                            "error": result.error_message or "Crawl failed"
                        })
                        continue
                    
                    content = extract_content(result)
                    
                    if not content or len(content) < 50:
                        errors.append({
                            "url": url,
                            "error": "No substantial content extracted"
                        })
                        continue
                    
                    results_list.append({
                        "url": url,
                        "content": content,
                        "title": result.metadata.get("title", "") if result.metadata else "",
                        "content_length": len(content)
                    })
                except Exception as e:
                    errors.append({
                        "url": url,
                        "error": str(e)
                    })
        
        return {
            "results": results_list,
            "errors": errors,
            "total_urls": len(urls),
            "successful": len(results_list),
            "failed": len(errors)
        }
        
    except Exception as e:
        import traceback
        return {
            "results": [],
            "errors": [{"url": "all", "error": str(e)}],
            "total_urls": len(urls),
            "successful": 0,
            "failed": len(urls),
            "traceback": traceback.format_exc()
        }


def main():
    """Main entry point for the worker script."""
    if len(sys.argv) < 2:
        print(json.dumps({"content": None, "error": "No URL provided"}))
        sys.exit(1)

    # Parse arguments
    args = sys.argv[1:]
    use_cache = "--cache" in args
    multi_mode = "--multi" in args
    
    # Remove flags from args
    urls = [arg for arg in args if not arg.startswith("--")]
    
    if not urls:
        print(json.dumps({"content": None, "error": "No URL provided"}))
        sys.exit(1)

    try:
        if multi_mode:
            # Multi-URL crawling (works with 1 or more URLs)
            result = asyncio.run(crawl_multiple(urls, use_cache))
        else:
            # Single URL crawling
            result = asyncio.run(crawl_single(urls[0], use_cache))
        
        print(json.dumps(result))
        
        # Exit with error code if there was an error
        if result.get("error") or (result.get("failed", 0) > 0 and result.get("successful", 0) == 0):
            sys.exit(1)
            
    except Exception as e:
        print(json.dumps({"content": None, "error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()

# Crawl4AI Integration Guide

## Overview

This project uses [Crawl4AI](https://docs.crawl4ai.com/) (v0.7.4+) as the primary web scraping and crawling solution. Crawl4AI is an open-source, LLM-friendly web crawler that provides superior content extraction with JavaScript rendering support.

## Key Features

- **JavaScript Rendering**: Full support for dynamic websites using Playwright
- **LLM-Optimized Output**: Generates clean markdown perfect for RAG pipelines
- **Concurrent Crawling**: Built-in support for multi-URL crawling with `arun_many()`
- **Intelligent Caching**: Configurable cache modes for efficiency
- **Content Filtering**: Advanced content extraction and filtering strategies
- **No API Keys Required**: Free and open-source

## Architecture

### Files Modified

1. **`app/services/web_scraper.py`**
   - Main scraping service using `AsyncWebCrawler`
   - Direct async implementation (no subprocess)
   - Functions: `scrape_website()`, `scrape_with_metadata()`, `scrape_multiple_urls()`

2. **`app/services/site_crawler.py`**
   - Multi-page crawling with sitemap support
   - Uses `AsyncWebCrawler` for content extraction
   - Supports both sitemap-based and link-following crawling

3. **`app/services/_crawl4ai_worker.py`**
   - Legacy worker script (kept for backward compatibility)
   - No longer used by default
   - Can be used standalone if needed

4. **`requirements.txt`**
   - Updated to `crawl4ai>=0.7.4`
   - Added `playwright>=1.40.0`

## Installation

### 1. Install Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 2. Setup Crawl4AI

```bash
# Run the setup command to install browser dependencies
crawl4ai-setup

# (Optional) Verify installation
crawl4ai-doctor
```

This will install and configure Playwright browsers needed for JavaScript rendering.

## Usage Examples

### Basic Website Scraping

```python
from app.services.web_scraper import scrape_website

# Simple scraping
content = await scrape_website("https://example.com")
print(content)  # Returns cleaned markdown content
```

### Scraping with Metadata

```python
from app.services.web_scraper import scrape_with_metadata

result = await scrape_with_metadata("https://example.com")
print(result["content"])      # Page content
print(result["title"])         # Page title
print(result["description"])   # Meta description
print(result["author"])        # Author (if available)
```

### Multi-URL Scraping

```python
from app.services.web_scraper import scrape_multiple_urls

urls = [
    "https://example.com/page1",
    "https://example.com/page2",
    "https://example.com/page3"
]

results = await scrape_multiple_urls(urls)
for result in results:
    if "error" not in result:
        print(f"✓ {result['url']}: {len(result['content'])} chars")
    else:
        print(f"✗ {result['url']}: {result['error']}")
```

### Site Crawling

```python
from app.services.site_crawler import crawl_website

# Crawl a website with progress updates
async for progress in crawl_website("https://example.com", max_pages=10):
    print(f"Stage: {progress.stage}")
    print(f"Message: {progress.message}")
    print(f"Progress: {progress.percent}%")
    
    if progress.stage == "complete":
        # Access all crawled pages
        for page in progress.pages_content:
            if page.success:
                print(f"✓ {page.url}: {page.title}")
```

## Configuration

### Browser Configuration

The scraper uses optimized browser settings:

```python
from crawl4ai import BrowserConfig

browser_config = BrowserConfig(
    browser_type="chromium",
    headless=True,
    verbose=False,
    extra_args=[
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--no-sandbox"
    ]
)
```

### Crawler Configuration

Content extraction settings:

```python
from crawl4ai import CrawlerRunConfig, CacheMode

crawler_config = CrawlerRunConfig(
    cache_mode=CacheMode.BYPASS,
    word_count_threshold=10,
    remove_overlay_elements=True,
    excluded_tags=['nav', 'footer', 'aside', 'header', 'script', 'style', 'noscript'],
    wait_until="networkidle",
    page_timeout=60000,
    process_iframes=False,
    remove_forms=True
)
```

## Cache Modes

Crawl4AI supports different cache modes:

- `CacheMode.BYPASS`: Always fetch fresh content (default for scraping)
- `CacheMode.ENABLED`: Use cached content if available (default for crawling)
- `CacheMode.READ_ONLY`: Only read from cache, never write
- `CacheMode.WRITE_ONLY`: Only write to cache, never read

## API Endpoints

The integration is used in these API endpoints:

1. **POST `/api/bots/{bot_id}/scrape`**
   - Scrapes a single webpage
   - Uses `scrape_website()`

2. **POST `/api/bots/{bot_id}/crawl`**
   - Crawls multiple pages from a website
   - Uses `crawl_website()` with streaming progress

## Performance Considerations

### Concurrency

- `scrape_multiple_urls()` uses `arun_many()` for parallel scraping
- Site crawler respects rate limits with configurable delays
- Resource-aware dispatching for large-scale crawls

### Caching

- Single-page scraping: `CacheMode.BYPASS` for fresh content
- Multi-page crawling: `CacheMode.ENABLED` for efficiency
- Cache stored in `.crawl4ai` directory

### Timeouts

- Page timeout: 60 seconds
- Network idle wait: Until no network activity
- Graceful error handling for timeout scenarios

## Troubleshooting

### Installation Issues

If you encounter browser installation issues:

```bash
# Manually install Playwright browsers
playwright install chromium

# Or use crawl4ai setup
crawl4ai-setup
```

### Memory Issues

For large crawls, monitor memory usage:

```python
# Limit concurrent operations
crawler_config = CrawlerRunConfig(
    # ... other settings
    max_concurrent_pages=3  # Limit concurrent pages
)
```

### Rate Limiting

If getting rate-limited:

```python
# Increase delay between requests
crawler = SiteCrawler(
    base_url=url,
    delay_between_requests=2.0  # 2 seconds between requests
)
```

## Migration from Old Implementation

### Changes from Previous Version

1. **No Subprocess**: Direct async implementation instead of spawning worker processes
2. **Simplified API**: Cleaner function signatures with better type hints
3. **Better Markdown**: Uses Crawl4AI's markdown generator instead of BeautifulSoup
4. **Metadata Support**: Native metadata extraction from Crawl4AI results
5. **Concurrent Scraping**: Built-in `arun_many()` support

### Breaking Changes

None - the public API remains the same:
- `scrape_website(url)` → Returns markdown string
- `scrape_with_metadata(url)` → Returns dict with metadata
- `crawl_website(url, max_pages)` → AsyncGenerator of progress updates

## Advanced Features

### Custom Extraction Strategies

For structured data extraction:

```python
from crawl4ai import JsonCssExtractionStrategy

schema = {
    "name": "Products",
    "baseSelector": "div.product",
    "fields": [
        {"name": "title", "selector": "h2", "type": "text"},
        {"name": "price", "selector": ".price", "type": "text"},
        {"name": "link", "selector": "a", "type": "attribute", "attribute": "href"}
    ]
}

crawler_config = CrawlerRunConfig(
    extraction_strategy=JsonCssExtractionStrategy(schema)
)
```

### LLM-Based Extraction

For complex extraction with AI:

```python
from crawl4ai import LLMExtractionStrategy, LLMConfig
from pydantic import BaseModel

class Product(BaseModel):
    name: str
    price: float
    description: str

crawler_config = CrawlerRunConfig(
    extraction_strategy=LLMExtractionStrategy(
        llm_config=LLMConfig(provider="openai/gpt-4"),
        schema=Product.model_json_schema(),
        instruction="Extract product information"
    )
)
```

## References

- [Crawl4AI Documentation](https://docs.crawl4ai.com/)
- [GitHub Repository](https://github.com/unclecode/crawl4ai)
- [Quick Start Guide](https://docs.crawl4ai.com/core/quickstart/)
- [API Reference](https://docs.crawl4ai.com/api/async-webcrawler/)

## Support

For issues specific to Crawl4AI:
- [GitHub Issues](https://github.com/unclecode/crawl4ai/issues)
- [Discord Community](https://discord.gg/jP8KfhDhyN)

For issues with this integration:
- Check the error logs in the FastAPI server
- Verify Playwright browsers are installed (`playwright install`)
- Ensure sufficient memory for large crawls

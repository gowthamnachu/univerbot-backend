"""
Crawl4AI Setup and Verification Script
Run this after installing requirements to ensure everything is configured correctly.
"""

import asyncio
import sys


async def verify_crawl4ai():
    """Verify Crawl4AI installation and basic functionality."""
    
    print("=" * 60)
    print("Crawl4AI Installation Verification")
    print("=" * 60)
    print()
    
    # Step 1: Check imports
    print("📦 Step 1: Checking imports...")
    try:
        from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode
        print("✅ Crawl4AI imports successful")
    except ImportError as e:
        print(f"❌ Failed to import Crawl4AI: {e}")
        print("   Run: pip install crawl4ai>=0.7.4")
        return False
    
    # Step 2: Check Playwright
    print("\n🎭 Step 2: Checking Playwright...")
    try:
        import playwright
        print("✅ Playwright installed")
    except ImportError:
        print("❌ Playwright not found")
        print("   Run: pip install playwright")
        return False
    
    # Step 3: Test basic crawl
    print("\n🌐 Step 3: Testing basic crawl...")
    try:
        browser_config = BrowserConfig(
            browser_type="chromium",
            headless=True,
            verbose=False
        )
        
        crawler_config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            word_count_threshold=5,
            page_timeout=30000
        )
        
        print("   Crawling example.com...")
        async with AsyncWebCrawler(config=browser_config) as crawler:
            result = await crawler.arun(
                url="https://example.com",
                config=crawler_config
            )
            
            if result.success:
                content_length = len(result.markdown.raw_markdown) if result.markdown else 0
                print(f"✅ Successfully crawled example.com")
                print(f"   Content length: {content_length} characters")
                print(f"   URL: {result.url}")
                
                if content_length < 50:
                    print("⚠️  Warning: Content seems short, but crawl was successful")
            else:
                print(f"❌ Crawl failed: {result.error_message}")
                return False
                
    except Exception as e:
        print(f"❌ Test crawl failed: {e}")
        print("\n   This might mean Playwright browsers aren't installed.")
        print("   Run: playwright install chromium")
        print("   Or: crawl4ai-setup")
        return False
    
    # Step 4: Check our services
    print("\n🔧 Step 4: Checking service implementations...")
    try:
        from app.services.web_scraper import scrape_website, scrape_with_metadata
        from app.services.site_crawler import crawl_website, SiteCrawler
        print("✅ Service imports successful")
    except ImportError as e:
        print(f"❌ Failed to import services: {e}")
        return False
    
    # Step 5: Test our scraper
    print("\n🧪 Step 5: Testing our scraper service...")
    try:
        from app.services.web_scraper import scrape_website
        
        print("   Testing scrape_website()...")
        content = await scrape_website("https://example.com")
        
        if content and len(content) > 50:
            print(f"✅ scrape_website() works! ({len(content)} chars)")
        else:
            print(f"⚠️  scrape_website() returned short content: {len(content)} chars")
            
    except Exception as e:
        print(f"❌ scrape_website() test failed: {e}")
        return False
    
    # All checks passed
    print("\n" + "=" * 60)
    print("✅ All checks passed! Crawl4AI is ready to use.")
    print("=" * 60)
    print()
    print("📚 Documentation:")
    print("   - Integration guide: backend/CRAWL4AI_INTEGRATION.md")
    print("   - Migration notes: backend/CRAWL4AI_MIGRATION.md")
    print("   - Official docs: https://docs.crawl4ai.com/")
    print()
    
    return True


async def main():
    """Main entry point."""
    success = await verify_crawl4ai()
    
    if not success:
        print("\n❌ Setup verification failed. Please fix the issues above.")
        sys.exit(1)
    else:
        print("🎉 You're all set! Start your server and test the scraping endpoints.")
        sys.exit(0)


if __name__ == "__main__":
    print("\n🚀 Starting Crawl4AI setup verification...\n")
    asyncio.run(main())

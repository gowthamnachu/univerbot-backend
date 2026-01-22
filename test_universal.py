from app.services.web_scraper import scrape_website
import asyncio

async def test():
    # Test different types of websites
    test_urls = [
        ("Hindustan Times", "https://www.hindustantimes.com/world-news/thousands-join-funeral-prayers-for-bangladesh-ex-pm-khaleda-zia-jaishankar-conveys-indias-condolences-101767171828936.html"),
        ("Wikipedia", "https://en.wikipedia.org/wiki/Python_(programming_language)"),
    ]
    
    for name, url in test_urls:
        try:
            print(f"\n{'='*60}")
            print(f"Testing: {name}")
            print(f"URL: {url}")
            print('='*60)
            
            result = await scrape_website(url)
            print(f"✓ Success! Extracted {len(result)} characters")
            print(f"\nFirst 300 chars:\n{result[:300]}...")
            
        except Exception as e:
            print(f"✗ Failed: {e}")

asyncio.run(test())

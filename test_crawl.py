import asyncio
import sys
sys.path.insert(0, '.')
from app.services._crawl4ai_worker import crawl_single

async def test_crawl():
    urls = [
        'https://kalakritam.in/about',
        'https://example.com',  # Simple test site
    ]
    
    for url in urls:
        print(f"\n{'='*80}")
        print(f"CRAWLING: {url}")
        print(f"{'='*80}\n")
        
        result = await crawl_single(url)
        
        print(f"\n{'='*80}")
        print("CRAWL RESULTS")
        print(f"{'='*80}")
        print(f"\nURL: {result.get('url')}")
        print(f"Title: {result.get('title')}")
        print(f"Error: {result.get('error')}")
        print(f"Content Length: {result.get('content_length')} characters")
        
        print(f"\n{'='*80}")
        print("CONTENT PREVIEW (first 2000 chars)")
        print(f"{'='*80}\n")
        content = result.get('content', '')
        if content:
            print(content[:2000])
            
            if len(content) > 2000:
                print(f"\n{'='*80}")
                print("CONTENT END (last 500 chars)")
                print(f"{'='*80}\n")
                print(content[-500:])
        else:
            print("No content extracted")
        
        print(f"\n{'='*80}\n")

if __name__ == "__main__":
    asyncio.run(test_crawl())

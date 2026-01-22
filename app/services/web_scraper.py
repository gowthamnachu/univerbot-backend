"""
Professional Web Scraping Service for UniverBot
Uses Crawl4AI for superior content extraction with:
- JavaScript rendering support via Playwright
- LLM-optimized markdown output
- Better structure preservation
- Adaptive crawling capabilities

Based on official Crawl4AI documentation: https://docs.crawl4ai.com/

Windows Compatibility:
- Uses subprocess worker to bypass Windows event loop limitations
- This is the most reliable approach for Windows + uvicorn + Playwright
"""

import asyncio
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

# Path to the worker script (same directory as this file)
# Resolve to absolute path to ensure it works from any working directory
_WORKER_SCRIPT = Path(__file__).resolve().parent / "_crawl4ai_worker.py"

# Log the worker script path at module load time for debugging
logger.info(f"Crawl4AI worker script path: {_WORKER_SCRIPT}")
logger.info(f"Worker script exists: {_WORKER_SCRIPT.exists()}")


# ---------------------------------------------------------------------------
# Public async entry point
# ---------------------------------------------------------------------------


async def scrape_website(url: str) -> str:
    """
    Extract main content from a website URL using Crawl4AI.
    
    On Windows, spawns a separate Python process to avoid event loop issues.
    
    Args:
        url: The URL to scrape
        
    Returns:
        Cleaned markdown content from the page
        
    Raises:
        ValueError: If URL is invalid
        Exception: If scraping fails
    """
    # Strip whitespace from URL
    url = url.strip()
    
    if not url.startswith(("http://", "https://")):
        raise ValueError("URL must start with http:// or https://")

    logger.info(f"🌐 Scraping URL: {url}")

    try:
        # Run worker script in a separate process (blocking call in thread pool)
        # Use asyncio.to_thread for better compatibility with uvicorn
        content = await asyncio.to_thread(_run_worker_process, url)

        logger.info(f"📄 Extracted content: {len(content)} characters")

        if len(content) < 100:
            raise Exception(
                "Extracted content is too short. The website may have:\n"
                "1. Very little text content\n"
                "2. Heavy JavaScript that didn't render properly\n"
                "3. Anti-scraping protection\n"
                "Try a different URL or upload a document instead."
            )

        return content

    except Exception as e:
        logger.error(f"❌ Scraping error for {url}: {str(e)}")
        raise


# ---------------------------------------------------------------------------
# Subprocess-based scraping
# ---------------------------------------------------------------------------


def _run_worker_process(url: str) -> str:
    """
    Spawn a separate Python process to run Crawl4AI.
    This completely bypasses Windows event loop limitations.
    """
    # Verify worker script exists
    if not _WORKER_SCRIPT.exists():
        raise Exception(f"Worker script not found at: {_WORKER_SCRIPT}")
    
    logger.info(f"🔧 Running worker: {sys.executable} {_WORKER_SCRIPT} {url}")
    
    # Set environment to use UTF-8 encoding for subprocess
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    
    try:
        result = subprocess.run(
            [sys.executable, str(_WORKER_SCRIPT), url],
            capture_output=True,
            timeout=120,  # 2 minute timeout
            cwd=str(_WORKER_SCRIPT.parent),
            env=env,
        )
    except subprocess.TimeoutExpired:
        raise Exception("Scraping timed out after 120 seconds. The website may be too slow or blocking automated access.")
    except Exception as e:
        raise Exception(f"Failed to run worker process: {str(e)}")
    
    # Decode output as UTF-8
    stdout = result.stdout.decode("utf-8", errors="ignore").strip() if result.stdout else ""
    stderr = result.stderr.decode("utf-8", errors="ignore").strip() if result.stderr else ""
    
    logger.debug(f"Worker stdout length: {len(stdout)}")
    logger.debug(f"Worker stderr length: {len(stderr)}")
    logger.debug(f"Worker return code: {result.returncode}")
    
    # Find the JSON in the output (it might have progress messages before it)
    json_start = stdout.rfind('{"content":')
    if json_start == -1:
        json_start = stdout.rfind('{"error":')
    
    if json_start != -1:
        json_str = stdout[json_start:]
        try:
            data = json.loads(json_str)
            if data.get("error"):
                logger.error(f"Worker returned error: {data['error']}")
                raise Exception(data["error"])
            
            content = data.get("content", "")
            if not content:
                logger.error("Worker returned empty content")
                raise Exception("No content returned from worker")
            
            logger.info(f"✅ Worker succeeded, got {len(content)} chars")
            return content
        except json.JSONDecodeError as e:
            logger.error(f"JSON parse error: {e}, json_str: {json_str[:200]}")
            pass
    
    # If we couldn't parse JSON, check return code
    if result.returncode != 0:
        # Crawl4AI outputs progress to stderr, so only treat it as error if no stdout
        if not stdout:
            logger.error(f"Worker failed with no stdout. stderr: {stderr[:500]}")
            raise Exception(f"Worker process failed: {stderr[:500] if stderr else 'Unknown error'}")
    
    # Try to parse the full stdout as JSON
    try:
        data = json.loads(stdout)
        if data.get("error"):
            logger.error(f"Worker returned error: {data['error']}")
            raise Exception(data["error"])
        
        content = data.get("content", "")
        if not content:
            logger.error("Worker returned empty content (full parse)")
            raise Exception("No content returned from worker")
        
        logger.info(f"✅ Worker succeeded (full parse), got {len(content)} chars")
        return content
    except json.JSONDecodeError:
        logger.error(f"Could not parse worker output. stdout: {stdout[:300]}, stderr: {stderr[:300]}")
        raise Exception(f"Invalid worker output. Check if Crawl4AI is installed properly.")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def clean_extracted_text(text: str) -> str:
    """Clean and normalize extracted text content."""
    if not text:
        return ""
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------------------------------------------------------------------------
# Additional utility functions (metadata / bulk)
# ---------------------------------------------------------------------------


async def scrape_with_metadata(url: str) -> Dict[str, Any]:
    """
    Extract content along with metadata from a URL using Crawl4AI.
    
    Args:
        url: The URL to scrape
        
    Returns:
        Dictionary with content and metadata
    """
    if not url.startswith(("http://", "https://")):
        raise ValueError("URL must start with http:// or https://")

    # For metadata, we use the basic scrape and return with basic metadata
    # Full metadata extraction would require running the worker with different config
    content = await scrape_website(url)
    
    return {
        "content": content,
        "title": "",  # Not extracted in subprocess mode
        "description": "",
        "author": "",
        "url": url,
        "sitename": "",
    }


def _run_worker_process_multi(urls: List[str], use_cache: bool = True) -> Dict[str, Any]:
    """
    Spawn a separate Python process to crawl multiple URLs in parallel.
    Uses Crawl4AI's arun_many for efficient batch processing.
    """
    if not _WORKER_SCRIPT.exists():
        raise Exception(f"Worker script not found at: {_WORKER_SCRIPT}")
    
    logger.info(f"🔧 Running multi-URL worker for {len(urls)} URLs")
    
    # Set environment to use UTF-8 encoding
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    
    # Build command with --multi flag
    cmd = [sys.executable, str(_WORKER_SCRIPT), "--multi"]
    if use_cache:
        cmd.append("--cache")
    cmd.extend(urls)
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            timeout=300,  # 5 minute timeout for multiple URLs
            cwd=str(_WORKER_SCRIPT.parent),
            env=env,
        )
    except subprocess.TimeoutExpired:
        raise Exception("Multi-URL scraping timed out after 5 minutes.")
    except Exception as e:
        raise Exception(f"Failed to run worker process: {str(e)}")
    
    # Decode output
    stdout = result.stdout.decode("utf-8", errors="ignore").strip() if result.stdout else ""
    stderr = result.stderr.decode("utf-8", errors="ignore").strip() if result.stderr else ""
    
    logger.debug(f"Multi-worker stdout length: {len(stdout)}")
    
    # Find JSON in output
    json_start = stdout.rfind('{"results":')
    if json_start == -1:
        json_start = stdout.rfind('{"error":')
    
    if json_start != -1:
        json_str = stdout[json_start:]
        try:
            data = json.loads(json_str)
            logger.info(f"✅ Multi-worker: {data.get('successful', 0)}/{data.get('total_urls', 0)} URLs successful")
            return data
        except json.JSONDecodeError as e:
            logger.error(f"JSON parse error: {e}")
    
    raise Exception(f"Invalid worker output for multi-URL crawl")


async def scrape_multiple_urls(urls: List[str], use_cache: bool = True) -> List[Dict[str, Any]]:
    """
    Scrape multiple URLs in parallel using Crawl4AI's arun_many.
    Much faster than scraping one by one.
    
    Args:
        urls: List of URLs to scrape
        use_cache: Whether to use caching (default: True for multi-URL)
        
    Returns:
        List of results with content and metadata
    """
    if not urls:
        return []
    
    # Validate URLs
    valid_urls = [url for url in urls if url.startswith(("http://", "https://"))]
    if not valid_urls:
        raise ValueError("No valid URLs provided")
    
    logger.info(f"🌐 Scraping {len(valid_urls)} URLs in parallel")
    
    try:
        # Run multi-URL worker in thread pool
        data = await asyncio.to_thread(_run_worker_process_multi, valid_urls, use_cache)
        
        # Convert to expected format
        results: List[Dict[str, Any]] = []
        
        for item in data.get("results", []):
            results.append({
                "url": item.get("url", ""),
                "content": item.get("content", ""),
                "title": item.get("title", ""),
                "content_length": item.get("content_length", 0),
                "success": True
            })
        
        for error in data.get("errors", []):
            results.append({
                "url": error.get("url", ""),
                "error": error.get("error", "Unknown error"),
                "success": False
            })
        
        logger.info(f"📄 Multi-URL scrape complete: {data.get('successful', 0)} successful, {data.get('failed', 0)} failed")
        return results
        
    except Exception as e:
        logger.error(f"❌ Multi-URL scraping error: {str(e)}")
        # Return individual errors for all URLs
        return [{"url": url, "error": str(e), "success": False} for url in valid_urls]


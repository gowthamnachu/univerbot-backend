import secrets
import json
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse
from typing import List, Dict, Any, AsyncGenerator, Optional
from pydantic import BaseModel
from app.core.auth import get_current_user, verify_bot_ownership
from app.db import supabase_admin
from app.models import BotCreate, BotResponse, BotUpdate, DocumentResponse, TrainResponse, UploadResponse
from app.services.document_processor import process_document
from app.services.embeddings import generate_embeddings, store_embeddings
from app.services.web_scraper import scrape_website
from app.services.site_crawler import crawl_website, CrawlProgress
from app.limits import FREE_TIER_LIMITS, get_user_limits_summary

router = APIRouter()


class ScrapeRequest(BaseModel):
    url: str


class CrawlRequest(BaseModel):
    """Request body for site crawling."""
    url: str
    max_pages: Optional[int] = 10  # Default to 10 pages
    crawl_mode: Optional[str] = "auto"  # "auto", "sitemap", "links"


def generate_api_key() -> str:
    """Generate a secure API key."""
    return f"ub_{secrets.token_urlsafe(32)}"


@router.get("/{bot_id}/storage", response_model=Dict[str, Any])
async def get_bot_storage(
    bot_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get storage statistics for a bot's knowledge base."""
    try:
        # Verify bot ownership
        bot_response = supabase_admin.table("bots").select("*").eq("id", bot_id).eq("user_id", current_user["id"]).execute()
        if not bot_response.data:
            raise HTTPException(status_code=404, detail="Bot not found")
        
        # Get documents with file_type to separate websites from files
        doc_response = supabase_admin.table("documents").select("id, file_type", count="exact").eq("bot_id", bot_id).execute()
        document_count = doc_response.count or 0
        
        # Get chunk count and estimate storage
        chunk_response = supabase_admin.table("document_chunks").select("id, content", count="exact").eq("bot_id", bot_id).execute()
        chunk_count = chunk_response.count or 0
        
        # Calculate storage size (rough estimate)
        total_chars = sum(len(chunk.get("content", "")) for chunk in (chunk_response.data or []))
        storage_bytes = total_chars * 2  # UTF-8 rough estimate
        storage_kb = storage_bytes / 1024
        storage_mb = storage_kb / 1024
        
        # Vector storage estimate (1024 dimensions * 4 bytes per float)
        vector_storage_bytes = chunk_count * 1024 * 4
        vector_storage_mb = vector_storage_bytes / (1024 * 1024)
        
        total_storage_mb = storage_mb + vector_storage_mb
        
        # Get website/scraped document count
        website_docs = [d for d in (doc_response.data or []) if d.get("file_type") == "text/html"]
        file_docs = [d for d in (doc_response.data or []) if d.get("file_type") != "text/html"]
        website_count = len(website_docs)
        file_count = len(file_docs)
        
        # Use limits from configuration
        max_documents = FREE_TIER_LIMITS["max_documents_per_bot"]
        max_websites = FREE_TIER_LIMITS["max_websites_per_bot"]
        max_storage_mb = FREE_TIER_LIMITS["max_storage_per_bot_mb"]
        max_chunks = FREE_TIER_LIMITS["max_chunks_per_bot"]
        
        return {
            "bot_id": bot_id,
            "document_count": file_count,
            "website_count": website_count,
            "chunk_count": chunk_count,
            "storage": {
                "text_mb": round(storage_mb, 2),
                "vector_mb": round(vector_storage_mb, 2),
                "total_mb": round(total_storage_mb, 2),
                "total_gb": round(total_storage_mb / 1024, 3)
            },
            "limits": {
                "max_documents": max_documents,
                "max_websites": max_websites,
                "max_storage_mb": max_storage_mb,
                "max_chunks": max_chunks
            },
            "usage": {
                "documents_used": file_count,
                "documents_remaining": max(0, max_documents - file_count),
                "websites_used": website_count,
                "websites_remaining": max(0, max_websites - website_count),
                "chunks_used": chunk_count,
                "chunks_remaining": max(0, max_chunks - chunk_count),
                "storage_percentage": round((total_storage_mb / max_storage_mb) * 100, 2) if max_storage_mb > 0 else 0
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/create", response_model=BotResponse)
async def create_bot(
    bot_data: BotCreate,
    current_user: dict = Depends(get_current_user)
):
    """Create a new bot."""
    # Check bot limit for user
    existing_bots = supabase_admin.table("bots").select("id", count="exact").eq("user_id", current_user["id"]).execute()
    bot_count = existing_bots.count or 0
    max_bots = FREE_TIER_LIMITS["max_bots_per_user"]
    
    if bot_count >= max_bots:
        raise HTTPException(
            status_code=403, 
            detail=f"Bot limit reached. Free tier allows maximum {max_bots} bots. Please upgrade or delete an existing bot."
        )
    
    api_key = generate_api_key()
    
    data = {
        "user_id": current_user["id"],
        "name": bot_data.name,
        "description": bot_data.description,
        "system_prompt": bot_data.system_prompt,
        "api_key": api_key,
        "is_active": True,
    }
    
    response = supabase_admin.table("bots").insert(data).execute()
    
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to create bot")
    
    return response.data[0]


@router.get("/list", response_model=List[BotResponse])
async def list_bots(current_user: dict = Depends(get_current_user)):
    """List all bots for the current user."""
    response = supabase_admin.table("bots").select("*").eq("user_id", current_user["id"]).order("created_at", desc=True).execute()
    return response.data or []


@router.get("/{bot_id}", response_model=BotResponse)
async def get_bot(
    bot_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get a specific bot."""
    bot = await verify_bot_ownership(bot_id, current_user["id"])
    return bot


@router.patch("/{bot_id}", response_model=BotResponse)
async def update_bot(
    bot_id: str,
    bot_data: BotUpdate,
    current_user: dict = Depends(get_current_user)
):
    """Update a bot."""
    await verify_bot_ownership(bot_id, current_user["id"])
    
    update_data = bot_data.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No data to update")
    
    response = supabase_admin.table("bots").update(update_data).eq("id", bot_id).execute()
    
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to update bot")
    
    return response.data[0]


@router.delete("/{bot_id}")
async def delete_bot(
    bot_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Delete a bot."""
    await verify_bot_ownership(bot_id, current_user["id"])
    
    # Delete associated document chunks
    supabase_admin.table("document_chunks").delete().eq("bot_id", bot_id).execute()
    
    # Delete associated documents
    supabase_admin.table("documents").delete().eq("bot_id", bot_id).execute()
    
    # Delete associated chat messages
    supabase_admin.table("chat_messages").delete().eq("bot_id", bot_id).execute()
    
    # Delete bot
    supabase_admin.table("bots").delete().eq("id", bot_id).execute()
    
    return {"success": True, "message": "Bot deleted successfully"}


@router.post("/{bot_id}/upload", response_model=UploadResponse)
async def upload_document(
    bot_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    """Upload a document to train the bot."""
    await verify_bot_ownership(bot_id, current_user["id"])
    
    # Check document limit (excluding websites)
    existing_docs = supabase_admin.table("documents").select("id, file_type", count="exact").eq("bot_id", bot_id).neq("file_type", "text/html").execute()
    doc_count = existing_docs.count or 0
    max_documents = FREE_TIER_LIMITS["max_documents_per_bot"]
    
    if doc_count >= max_documents:
        raise HTTPException(
            status_code=403,
            detail=f"Document limit reached. Free tier allows maximum {max_documents} documents per bot."
        )
    
    # Validate file type
    allowed_extensions = FREE_TIER_LIMITS["allowed_file_types"]
    file_ext = file.filename.split('.')[-1].lower() if file.filename else ""
    if file_ext not in allowed_extensions:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid file type. Allowed: {', '.join(allowed_extensions).upper()}"
        )
    
    # Read file content
    content = await file.read()
    file_size = len(content)
    
    # Check file size limit
    max_size_bytes = FREE_TIER_LIMITS["max_file_upload_size_mb"] * 1024 * 1024
    if file_size > max_size_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size is {FREE_TIER_LIMITS['max_file_upload_size_mb']} MB."
        )
    
    # Check chunk limit before processing
    existing_chunks = supabase_admin.table("document_chunks").select("id", count="exact").eq("bot_id", bot_id).execute()
    current_chunk_count = existing_chunks.count or 0
    max_chunks = FREE_TIER_LIMITS["max_chunks_per_bot"]
    
    # Process document into chunks
    chunks = await process_document(content, file.filename, file.content_type)
    
    if current_chunk_count + len(chunks) > max_chunks:
        raise HTTPException(
            status_code=403,
            detail=f"Chunk limit would be exceeded. Current: {current_chunk_count}, New: {len(chunks)}, Max: {max_chunks}. Try a smaller document."
        )
    
    # Store document metadata
    doc_data = {
        "bot_id": bot_id,
        "filename": file.filename,
        "file_path": f"documents/{bot_id}/{file.filename}",
        "file_type": file.content_type,
        "file_size": file_size,
        "chunk_count": len(chunks),
    }
    
    doc_response = supabase_admin.table("documents").insert(doc_data).execute()
    
    if not doc_response.data:
        raise HTTPException(status_code=500, detail="Failed to store document")
    
    document_id = doc_response.data[0]["id"]
    
    # Store chunks
    chunk_records = [
        {
            "document_id": document_id,
            "bot_id": bot_id,
            "content": chunk,
            "chunk_index": i,
        }
        for i, chunk in enumerate(chunks)
    ]
    
    chunk_response = supabase_admin.table("document_chunks").insert(chunk_records).execute()
    
    # Auto-generate embeddings for the new chunks
    if chunk_response.data:
        for chunk_record in chunk_response.data:
            try:
                embedding = await generate_embeddings(chunk_record["content"])
                await store_embeddings(chunk_record["id"], embedding)
            except Exception as e:
                print(f"Warning: Failed to generate embedding for chunk {chunk_record['id']}: {e}")
    
    # Calculate chunk details
    avg_chunk_size = sum(len(c) for c in chunks) / len(chunks) if chunks else 0
    estimated_vector_storage_kb = (len(chunks) * 1024 * 4) / 1024  # 1024 dims * 4 bytes
    estimated_text_storage_kb = sum(len(c.encode('utf-8')) for c in chunks) / 1024
    max_chunks = FREE_TIER_LIMITS["max_chunks_per_bot"]
    
    return UploadResponse(
        success=True,
        filename=file.filename,
        file_size=file_size,
        chunks=len(chunks),
        chunk_details={
            "file_size_kb": round(file_size / 1024, 2),
            "total_chunks": len(chunks),
            "avg_chunk_size_chars": round(avg_chunk_size),
            "estimated_text_storage_kb": round(estimated_text_storage_kb, 2),
            "estimated_vector_storage_kb": round(estimated_vector_storage_kb, 2),
            "estimated_total_storage_kb": round(estimated_text_storage_kb + estimated_vector_storage_kb, 2),
            "embeddings_generated": len(chunk_response.data) if chunk_response.data else 0,
            "chunks_remaining": max(0, max_chunks - current_chunk_count - len(chunks)),
        }
    )


@router.get("/{bot_id}/documents", response_model=List[DocumentResponse])
async def list_documents(
    bot_id: str,
    current_user: dict = Depends(get_current_user)
):
    """List all documents for a bot."""
    await verify_bot_ownership(bot_id, current_user["id"])
    
    response = supabase_admin.table("documents").select("*").eq("bot_id", bot_id).order("created_at", desc=True).execute()
    return response.data or []


@router.delete("/{bot_id}/documents/{document_id}")
async def delete_document(
    bot_id: str,
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Delete a document."""
    await verify_bot_ownership(bot_id, current_user["id"])
    
    # Delete associated chunks
    supabase_admin.table("document_chunks").delete().eq("document_id", document_id).execute()
    
    # Delete document
    supabase_admin.table("documents").delete().eq("id", document_id).execute()
    
    return {"success": True, "message": "Document deleted successfully"}


@router.post("/{bot_id}/train", response_model=TrainResponse)
async def train_bot(
    bot_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Train the bot by generating embeddings for all document chunks."""
    await verify_bot_ownership(bot_id, current_user["id"])
    
    # Get all chunks without embeddings
    response = supabase_admin.table("document_chunks").select("id, content").eq("bot_id", bot_id).is_("embedding", "null").execute()
    
    chunks = response.data or []
    
    if not chunks:
        return TrainResponse(
            success=True,
            message="No new chunks to process",
            chunks_processed=0
        )
    
    # Generate and store embeddings
    for chunk in chunks:
        embedding = await generate_embeddings(chunk["content"])
        await store_embeddings(chunk["id"], embedding)
    
    return TrainResponse(
        success=True,
        message=f"Successfully processed {len(chunks)} chunks",
        chunks_processed=len(chunks)
    )


@router.post("/{bot_id}/regenerate-key", response_model=BotResponse)
async def regenerate_api_key(
    bot_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Regenerate the API key for a bot."""
    await verify_bot_ownership(bot_id, current_user["id"])
    
    new_api_key = generate_api_key()
    
    response = supabase_admin.table("bots").update({"api_key": new_api_key}).eq("id", bot_id).execute()
    
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to regenerate API key")
    
    return response.data[0]


@router.post("/{bot_id}/scrape", response_model=UploadResponse)
async def scrape_url(
    bot_id: str,
    request: ScrapeRequest,
    current_user: dict = Depends(get_current_user)
):
    """Scrape a website and add content to knowledge base."""
    await verify_bot_ownership(bot_id, current_user["id"])
    
    # Check website limit
    existing_websites = supabase_admin.table("documents").select("id", count="exact").eq("bot_id", bot_id).eq("file_type", "text/html").execute()
    website_count = existing_websites.count or 0
    max_websites = FREE_TIER_LIMITS["max_websites_per_bot"]
    
    if website_count >= max_websites:
        raise HTTPException(
            status_code=403,
            detail=f"Website limit reached. Free tier allows maximum {max_websites} websites per bot."
        )
    
    # Check chunk limit before processing
    existing_chunks = supabase_admin.table("document_chunks").select("id", count="exact").eq("bot_id", bot_id).execute()
    current_chunk_count = existing_chunks.count or 0
    max_chunks = FREE_TIER_LIMITS["max_chunks_per_bot"]
    
    # Scrape website content
    try:
        scraped_content = await scrape_website(request.url)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to scrape website: {str(e)}")
    
    # Check content size limit
    max_content_size = FREE_TIER_LIMITS["max_scraped_content_size_kb"] * 1024
    if len(scraped_content.encode('utf-8')) > max_content_size:
        # Truncate content to max size
        scraped_content = scraped_content[:max_content_size]
    
    # Process scraped content into chunks
    chunks = await process_document(
        scraped_content.encode('utf-8'),
        f"scraped_{request.url.replace('https://', '').replace('http://', '').replace('/', '_')}.txt",
        "text/plain"
    )
    
    if current_chunk_count + len(chunks) > max_chunks:
        raise HTTPException(
            status_code=403,
            detail=f"Chunk limit would be exceeded. Current: {current_chunk_count}, New: {len(chunks)}, Max: {max_chunks}. Try a website with less content."
        )
    
    # Store document metadata
    doc_data = {
        "bot_id": bot_id,
        "filename": f"Website: {request.url}",
        "file_path": request.url,
        "file_type": "text/html",
        "file_size": len(scraped_content.encode('utf-8')),
        "chunk_count": len(chunks),
    }
    
    doc_response = supabase_admin.table("documents").insert(doc_data).execute()
    
    if not doc_response.data:
        raise HTTPException(status_code=500, detail="Failed to store document")
    
    document_id = doc_response.data[0]["id"]
    
    # Store chunks
    chunk_records = [
        {
            "document_id": document_id,
            "bot_id": bot_id,
            "content": chunk,
            "chunk_index": i,
        }
        for i, chunk in enumerate(chunks)
    ]
    
    chunk_response = supabase_admin.table("document_chunks").insert(chunk_records).execute()
    
    # Auto-generate embeddings for the new chunks
    if chunk_response.data:
        print(f"📊 Generating embeddings for {len(chunk_response.data)} chunks from scraped website...")
        for chunk_record in chunk_response.data:
            try:
                embedding = await generate_embeddings(chunk_record["content"])
                await store_embeddings(chunk_record["id"], embedding)
                print(f"✅ Generated embedding for chunk {chunk_record['id']}")
            except Exception as e:
                print(f"⚠️ Failed to generate embedding for chunk {chunk_record['id']}: {e}")
    
    # Calculate chunk details
    content_size_bytes = len(scraped_content.encode('utf-8'))
    avg_chunk_size = sum(len(c) for c in chunks) / len(chunks) if chunks else 0
    estimated_vector_storage_kb = (len(chunks) * 1024 * 4) / 1024  # 1024 dims * 4 bytes
    estimated_text_storage_kb = sum(len(c.encode('utf-8')) for c in chunks) / 1024
    
    return UploadResponse(
        success=True,
        filename=f"Website: {request.url}",
        file_size=content_size_bytes,
        chunks=len(chunks),
        chunk_details={
            "scraped_content_size_kb": round(content_size_bytes / 1024, 2),
            "total_chunks": len(chunks),
            "avg_chunk_size_chars": round(avg_chunk_size),
            "estimated_text_storage_kb": round(estimated_text_storage_kb, 2),
            "estimated_vector_storage_kb": round(estimated_vector_storage_kb, 2),
            "estimated_total_storage_kb": round(estimated_text_storage_kb + estimated_vector_storage_kb, 2),
            "embeddings_generated": len(chunk_response.data) if chunk_response.data else 0,
            "chunks_remaining": max(0, max_chunks - current_chunk_count - len(chunks)),
        }
    )


@router.post("/{bot_id}/scrape-stream")
async def scrape_url_stream(
    bot_id: str,
    request: ScrapeRequest,
    current_user: dict = Depends(get_current_user)
):
    """Scrape a website with live streaming progress updates."""
    await verify_bot_ownership(bot_id, current_user["id"])
    
    async def generate_progress() -> AsyncGenerator[str, None]:
        try:
            # Check website limit
            progress = {'stage': 'checking', 'message': 'Checking limits...'}
            print(f"📤 Sending: {progress}")
            yield f"data: {json.dumps(progress)}\n\n"
            
            existing_websites = supabase_admin.table("documents").select("id", count="exact").eq("bot_id", bot_id).eq("file_type", "text/html").execute()
            website_count = existing_websites.count or 0
            max_websites = FREE_TIER_LIMITS["max_websites_per_bot"]
            
            if website_count >= max_websites:
                error_msg = {'stage': 'error', 'message': f'Website limit reached ({max_websites} max)'}
                print(f"❌ Error: {error_msg}")
                yield f"data: {json.dumps(error_msg)}\n\n"
                return
            
            existing_chunks = supabase_admin.table("document_chunks").select("id", count="exact").eq("bot_id", bot_id).execute()
            current_chunk_count = existing_chunks.count or 0
            max_chunks = FREE_TIER_LIMITS["max_chunks_per_bot"]
            
            progress = {'stage': 'scraping', 'message': f'Scraping {request.url}...'}
            print(f"📤 Sending: {progress}")
            yield f"data: {json.dumps(progress)}\n\n"
            
            # Scrape website content
            try:
                print(f"🔍 Starting scrape for URL: {request.url}")
                scraped_content = await scrape_website(request.url)
                print(f"✅ Scrape successful! Content length: {len(scraped_content)} chars")
            except Exception as e:
                print(f"❌ Scrape failed: {str(e)}")
                import traceback
                traceback.print_exc()
                yield f"data: {json.dumps({'stage': 'error', 'message': f'Failed to scrape: {str(e)}'})}\n\n"
                return
            
            content_size_kb = round(len(scraped_content.encode('utf-8')) / 1024, 2)
            print(f"📊 Content size: {content_size_kb} KB")
            progress = {'stage': 'scraped', 'message': f'Scraped {content_size_kb} KB of content', 'content_size_kb': content_size_kb}
            print(f"📤 Sending: {progress}")
            yield f"data: {json.dumps(progress)}\n\n"
            
            # Check content size limit
            max_content_size = FREE_TIER_LIMITS["max_scraped_content_size_kb"] * 1024
            max_content_kb = FREE_TIER_LIMITS["max_scraped_content_size_kb"]
            if len(scraped_content.encode('utf-8')) > max_content_size:
                scraped_content = scraped_content[:max_content_size]
                progress = {'stage': 'truncated', 'message': f'Content truncated to {max_content_kb} KB'}
                print(f"📤 Sending: {progress}")
                yield f"data: {json.dumps(progress)}\n\n"
            
            progress = {'stage': 'chunking', 'message': 'Processing into chunks...'}
            print(f"📤 Sending: {progress}")
            yield f"data: {json.dumps(progress)}\n\n"
            
            # Process scraped content into chunks
            chunks = await process_document(
                scraped_content.encode('utf-8'),
                f"scraped_{request.url.replace('https://', '').replace('http://', '').replace('/', '_')}.txt",
                "text/plain"
            )
            
            yield f"data: {json.dumps({'stage': 'chunked', 'message': f'Created {len(chunks)} chunks', 'total_chunks': len(chunks)})}\n\n"
            
            if current_chunk_count + len(chunks) > max_chunks:
                yield f"data: {json.dumps({'stage': 'error', 'message': f'Chunk limit exceeded. Current: {current_chunk_count}, New: {len(chunks)}, Max: {max_chunks}'})}\n\n"
                return
            
            yield f"data: {json.dumps({'stage': 'storing', 'message': 'Storing document metadata...'})}\n\n"
            
            # Store document metadata
            doc_data = {
                "bot_id": bot_id,
                "filename": f"Website: {request.url}",
                "file_path": request.url,
                "file_type": "text/html",
                "file_size": len(scraped_content.encode('utf-8')),
                "chunk_count": len(chunks),
            }
            
            doc_response = supabase_admin.table("documents").insert(doc_data).execute()
            
            if not doc_response.data:
                yield f"data: {json.dumps({'stage': 'error', 'message': 'Failed to store document'})}\n\n"
                return
            
            document_id = doc_response.data[0]["id"]
            
            # Store chunks
            chunk_records = [
                {
                    "document_id": document_id,
                    "bot_id": bot_id,
                    "content": chunk,
                    "chunk_index": i,
                }
                for i, chunk in enumerate(chunks)
            ]
            
            chunk_response = supabase_admin.table("document_chunks").insert(chunk_records).execute()
            
            yield f"data: {json.dumps({'stage': 'stored', 'message': f'Stored {len(chunks)} chunks', 'chunks_stored': len(chunks)})}\n\n"
            
            # Generate embeddings with live progress
            if chunk_response.data:
                total = len(chunk_response.data)
                embeddings_done = 0
                
                for i, chunk_record in enumerate(chunk_response.data):
                    try:
                        embedding = await generate_embeddings(chunk_record["content"])
                        await store_embeddings(chunk_record["id"], embedding)
                        embeddings_done += 1
                        
                        yield f"data: {json.dumps({'stage': 'embedding', 'message': f'Generating embeddings... {embeddings_done}/{total}', 'current': embeddings_done, 'total': total, 'percent': round((embeddings_done/total)*100)})}\n\n"
                    except Exception as e:
                        yield f"data: {json.dumps({'stage': 'embedding_error', 'message': f'Failed chunk {i+1}: {str(e)}'})}\n\n"
            
            # Calculate final stats
            content_size_bytes = len(scraped_content.encode('utf-8'))
            avg_chunk_size = sum(len(c) for c in chunks) / len(chunks) if chunks else 0
            estimated_vector_storage_kb = (len(chunks) * 1024 * 4) / 1024
            estimated_text_storage_kb = sum(len(c.encode('utf-8')) for c in chunks) / 1024
            
            final_data = {
                "stage": "complete",
                "message": "Scraping complete!",
                "success": True,
                "filename": f"Website: {request.url}",
                "file_size": content_size_bytes,
                "chunks": len(chunks),
                "chunk_details": {
                    "scraped_content_size_kb": round(content_size_bytes / 1024, 2),
                    "total_chunks": len(chunks),
                    "avg_chunk_size_chars": round(avg_chunk_size),
                    "estimated_text_storage_kb": round(estimated_text_storage_kb, 2),
                    "estimated_vector_storage_kb": round(estimated_vector_storage_kb, 2),
                    "estimated_total_storage_kb": round(estimated_text_storage_kb + estimated_vector_storage_kb, 2),
                    "embeddings_generated": embeddings_done if chunk_response.data else 0,
                    "chunks_remaining": max(0, max_chunks - current_chunk_count - len(chunks)),
                }
            }
            
            yield f"data: {json.dumps(final_data)}\n\n"
            
        except Exception as e:
            yield f"data: {json.dumps({'stage': 'error', 'message': str(e)})}\n\n"
    
    return StreamingResponse(
        generate_progress(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


@router.post("/{bot_id}/crawl-site")
async def crawl_site_stream(
    bot_id: str,
    request: CrawlRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Crawl an entire website with sitemap discovery and multi-page scraping.
    
    This is the enterprise-grade approach that:
    1. Discovers pages via sitemap.xml (if available)
    2. Falls back to link following if no sitemap
    3. Crawls multiple pages respecting limits
    4. Generates embeddings for all content
    
    Returns: StreamingResponse with live progress updates
    """
    await verify_bot_ownership(bot_id, current_user["id"])
    
    # Determine max pages based on tier limits
    tier_max_pages = FREE_TIER_LIMITS.get("max_crawl_pages_per_site", 10)
    max_pages = min(request.max_pages or 10, tier_max_pages)
    
    async def generate_progress() -> AsyncGenerator[str, None]:
        try:
            # Check limits
            yield f"data: {json.dumps({'stage': 'checking', 'message': 'Checking limits...'})}\n\n"
            
            existing_websites = supabase_admin.table("documents").select("id", count="exact").eq("bot_id", bot_id).eq("file_type", "text/html").execute()
            website_count = existing_websites.count or 0
            max_websites = FREE_TIER_LIMITS["max_websites_per_bot"]
            
            if website_count >= max_websites:
                yield f"data: {json.dumps({'stage': 'error', 'message': f'Website limit reached ({max_websites} max). Delete existing websites first.'})}\n\n"
                return
            
            existing_chunks = supabase_admin.table("document_chunks").select("id", count="exact").eq("bot_id", bot_id).execute()
            current_chunk_count = existing_chunks.count or 0
            max_chunks = FREE_TIER_LIMITS["max_chunks_per_bot"]
            
            if current_chunk_count >= max_chunks:
                yield f"data: {json.dumps({'stage': 'error', 'message': f'Chunk limit reached ({max_chunks} max). Delete some documents first.'})}\n\n"
                return
            
            # Start crawling
            yield f"data: {json.dumps({'stage': 'starting', 'message': f'Starting to crawl {request.url} (max {max_pages} pages)...'})}\n\n"
            
            all_content = []
            crawl_stats = {"pages_found": 0, "pages_crawled": 0, "pages_success": 0}
            
            async for progress in crawl_website(request.url, max_pages=max_pages):
                # Forward crawl progress
                progress_data = {
                    "stage": progress.stage,
                    "message": progress.message,
                    "urls_found": progress.urls_found,
                    "urls_crawled": progress.urls_crawled,
                    "urls_total": progress.urls_total,
                    "current_url": progress.current_url,
                    "percent": progress.percent
                }
                yield f"data: {json.dumps(progress_data)}\n\n"
                
                # Collect final results
                if progress.stage == "complete":
                    all_content = [p for p in progress.pages_content if p.success and p.content]
                    crawl_stats["pages_found"] = progress.urls_found
                    crawl_stats["pages_crawled"] = progress.urls_crawled
                    crawl_stats["pages_success"] = len(all_content)
            
            if not all_content:
                yield f"data: {json.dumps({'stage': 'error', 'message': 'No content could be extracted from the website'})}\n\n"
                return
            
            yield f"data: {json.dumps({'stage': 'processing', 'message': f'Processing {len(all_content)} pages into chunks...'})}\n\n"
            
            # Combine all content with page markers
            combined_content = ""
            for page in all_content:
                page_header = f"\n\n=== PAGE: {page.title or page.url} ===\n"
                page_header += f"URL: {page.url}\n\n"
                combined_content += page_header + page.content + "\n"
            
            # Check content size
            max_content_size = FREE_TIER_LIMITS["max_scraped_content_size_kb"] * 1024 * 3  # 3x for multi-page
            if len(combined_content.encode('utf-8')) > max_content_size:
                combined_content = combined_content[:max_content_size]
                yield f"data: {json.dumps({'stage': 'truncated', 'message': f'Content truncated to {round(max_content_size/1024)} KB'})}\n\n"
            
            content_size_kb = round(len(combined_content.encode('utf-8')) / 1024, 2)
            yield f"data: {json.dumps({'stage': 'content_ready', 'message': f'Combined {content_size_kb} KB of content from {len(all_content)} pages', 'content_size_kb': content_size_kb})}\n\n"
            
            # Process into chunks
            yield f"data: {json.dumps({'stage': 'chunking', 'message': 'Creating chunks...'})}\n\n"
            
            chunks = await process_document(
                combined_content.encode('utf-8'),
                f"site_crawl_{request.url.replace('https://', '').replace('http://', '').replace('/', '_')[:50]}.txt",
                "text/plain"
            )
            
            yield f"data: {json.dumps({'stage': 'chunked', 'message': f'Created {len(chunks)} chunks', 'total_chunks': len(chunks)})}\n\n"
            
            # Check chunk limit
            if current_chunk_count + len(chunks) > max_chunks:
                allowed_chunks = max_chunks - current_chunk_count
                if allowed_chunks <= 0:
                    yield f"data: {json.dumps({'stage': 'error', 'message': f'Chunk limit would be exceeded. Max: {max_chunks}'})}\n\n"
                    return
                chunks = chunks[:allowed_chunks]
                yield f"data: {json.dumps({'stage': 'chunks_limited', 'message': f'Limited to {len(chunks)} chunks due to storage limits'})}\n\n"
            
            # Store document
            yield f"data: {json.dumps({'stage': 'storing', 'message': 'Storing document metadata...'})}\n\n"
            
            doc_data = {
                "bot_id": bot_id,
                "filename": f"Site Crawl: {request.url} ({len(all_content)} pages)",
                "file_path": request.url,
                "file_type": "text/html",
                "file_size": len(combined_content.encode('utf-8')),
                "chunk_count": len(chunks),
            }
            
            doc_response = supabase_admin.table("documents").insert(doc_data).execute()
            
            if not doc_response.data:
                yield f"data: {json.dumps({'stage': 'error', 'message': 'Failed to store document'})}\n\n"
                return
            
            document_id = doc_response.data[0]["id"]
            
            # Store chunks
            chunk_records = [
                {
                    "document_id": document_id,
                    "bot_id": bot_id,
                    "content": chunk,
                    "chunk_index": i,
                }
                for i, chunk in enumerate(chunks)
            ]
            
            chunk_response = supabase_admin.table("document_chunks").insert(chunk_records).execute()
            yield f"data: {json.dumps({'stage': 'stored', 'message': f'Stored {len(chunks)} chunks'})}\n\n"
            
            # Generate embeddings
            if chunk_response.data:
                total = len(chunk_response.data)
                embeddings_done = 0
                
                for i, chunk_record in enumerate(chunk_response.data):
                    try:
                        embedding = await generate_embeddings(chunk_record["content"])
                        await store_embeddings(chunk_record["id"], embedding)
                        embeddings_done += 1
                        
                        yield f"data: {json.dumps({'stage': 'embedding', 'message': f'Generating embeddings... {embeddings_done}/{total}', 'current': embeddings_done, 'total': total, 'percent': round((embeddings_done/total)*100)})}\n\n"
                    except Exception as e:
                        yield f"data: {json.dumps({'stage': 'embedding_error', 'message': f'Failed chunk {i+1}: {str(e)}'})}\n\n"
            
            # Final stats
            content_size_bytes = len(combined_content.encode('utf-8'))
            avg_chunk_size = sum(len(c) for c in chunks) / len(chunks) if chunks else 0
            estimated_vector_storage_kb = (len(chunks) * 1024 * 4) / 1024
            estimated_text_storage_kb = sum(len(c.encode('utf-8')) for c in chunks) / 1024
            
            final_data = {
                "stage": "complete",
                "message": f"Successfully crawled {len(all_content)} pages!",
                "success": True,
                "filename": f"Site Crawl: {request.url}",
                "file_size": content_size_bytes,
                "chunks": len(chunks),
                "crawl_stats": {
                    "pages_discovered": crawl_stats["pages_found"],
                    "pages_crawled": crawl_stats["pages_crawled"],
                    "pages_with_content": len(all_content),
                    "urls_crawled": [p.url for p in all_content[:10]],  # First 10 URLs
                },
                "chunk_details": {
                    "total_content_size_kb": round(content_size_bytes / 1024, 2),
                    "total_chunks": len(chunks),
                    "avg_chunk_size_chars": round(avg_chunk_size),
                    "estimated_text_storage_kb": round(estimated_text_storage_kb, 2),
                    "estimated_vector_storage_kb": round(estimated_vector_storage_kb, 2),
                    "estimated_total_storage_kb": round(estimated_text_storage_kb + estimated_vector_storage_kb, 2),
                    "embeddings_generated": embeddings_done if chunk_response.data else 0,
                    "chunks_remaining": max(0, max_chunks - current_chunk_count - len(chunks)),
                }
            }
            
            yield f"data: {json.dumps(final_data)}\n\n"
            
        except Exception as e:
            yield f"data: {json.dumps({'stage': 'error', 'message': str(e)})}\n\n"
    
    return StreamingResponse(
        generate_progress(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


@router.get("/{bot_id}/document/{document_id}/content")
async def get_document_content(
    bot_id: str,
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get the content of a document with all its chunks."""
    await verify_bot_ownership(bot_id, current_user["id"])
    
    # Get document metadata
    doc_response = supabase_admin.table("documents").select("*").eq("id", document_id).eq("bot_id", bot_id).single().execute()
    
    if not doc_response.data:
        raise HTTPException(status_code=404, detail="Document not found")
    
    document = doc_response.data
    
    # Get all chunks for this document, ordered by chunk_index
    chunks_response = supabase_admin.table("document_chunks").select("id, content, chunk_index, created_at").eq("document_id", document_id).order("chunk_index").execute()
    
    chunks = chunks_response.data or []
    
    # Combine chunks to get full content
    full_content = "\n\n".join([chunk["content"] for chunk in chunks])
    
    return {
        "document": {
            "id": document["id"],
            "filename": document["filename"],
            "file_path": document["file_path"],
            "file_type": document["file_type"],
            "file_size": document["file_size"],
            "chunk_count": document["chunk_count"],
            "created_at": document["created_at"],
        },
        "chunks": [
            {
                "id": chunk["id"],
                "content": chunk["content"],
                "chunk_index": chunk["chunk_index"],
                "char_count": len(chunk["content"]),
            }
            for chunk in chunks
        ],
        "full_content": full_content,
        "total_characters": len(full_content),
    }


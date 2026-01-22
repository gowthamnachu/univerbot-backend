from fastapi import APIRouter, Depends
from typing import Dict, Any
from app.limits import FREE_TIER_LIMITS, PLATFORM_CAPACITY, get_user_limits_summary
from app.core.auth import get_current_user
from app.db import supabase_admin

router = APIRouter()


@router.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


@router.get("/limits")
async def get_limits() -> Dict[str, Any]:
    """Get the current free tier limits (public endpoint)."""
    return {
        "plan": "Free",
        "limits": get_user_limits_summary()
    }


@router.get("/user/usage")
async def get_user_usage(current_user: dict = Depends(get_current_user)) -> Dict[str, Any]:
    """Get the current user's usage statistics against their limits."""
    user_id = current_user["id"]
    
    # Get user's bot count
    bots_response = supabase_admin.table("bots").select("id", count="exact").eq("user_id", user_id).execute()
    bot_count = bots_response.count or 0
    bot_ids = [b["id"] for b in (bots_response.data or [])]
    
    # Get total documents across all bots
    doc_count = 0
    website_count = 0
    if bot_ids:
        docs_response = supabase_admin.table("documents").select("id, file_type", count="exact").in_("bot_id", bot_ids).execute()
        if docs_response.data:
            for doc in docs_response.data:
                if doc.get("file_type") == "text/html":
                    website_count += 1
                else:
                    doc_count += 1
    
    # Get total chunks across all bots
    chunk_count = 0
    if bot_ids:
        chunks_response = supabase_admin.table("document_chunks").select("id", count="exact").in_("bot_id", bot_ids).execute()
        chunk_count = chunks_response.count or 0
    
    # Estimate storage
    estimated_storage_mb = (chunk_count * 6) / 1024  # ~6KB per chunk
    
    return {
        "user_id": user_id,
        "plan": "Free",
        "usage": {
            "bots": {
                "used": bot_count,
                "limit": FREE_TIER_LIMITS["max_bots_per_user"],
                "remaining": max(0, FREE_TIER_LIMITS["max_bots_per_user"] - bot_count)
            },
            "total_documents": doc_count,
            "total_websites": website_count,
            "total_chunks": chunk_count,
            "estimated_storage_mb": round(estimated_storage_mb, 2),
            "storage_limit_mb": FREE_TIER_LIMITS["max_total_storage_per_user_mb"]
        },
        "limits": get_user_limits_summary()
    }

"""
UniverBot Free Tier Limits Configuration
=========================================

This file defines all the storage, usage, and resource limits for free tier users.

EXTERNAL SERVICES FREE TIER LIMITATIONS:
========================================

1. SUPABASE (Database & Auth):
   - Database Size: 500 MB
   - File Storage: 1 GB
   - Monthly API Requests: 500,000
   - Concurrent Connections: 60
   - Edge Functions: 500,000 invocations/month
   - Auth Users: Unlimited (free)

2. GEMINI API (Google AI):
   - Free Tier: 60 requests/minute (RPM)
   - 1 million tokens/minute (TPM)
   - 1,500 requests/day (RPD)
   - No cost for gemini-1.5-flash

3. COHERE API (Embeddings):
   - Free Trial: 1,000 API calls/month (embed)
   - Rate Limit: 100 calls/minute
   - After trial: Pay-as-you-go required

4. GROQ API (Alternative LLM):
   - Free Tier: 30 requests/minute
   - 14,400 requests/day
   - 6,000 tokens/minute

STORAGE CALCULATIONS:
=====================
- Profile data: ~1 KB per user
- Bot metadata: ~5 KB per bot
- Document metadata: ~2 KB per document
- Per Chunk (text): ~2 KB average
- Per Chunk embedding (1024 dims * 4 bytes): ~4 KB
- Total per chunk: ~6 KB
- Chat message: ~1 KB average

CAPACITY PLANNING (500 MB Database):
====================================
- Reserved for system/indexes: 50 MB
- Available for user data: 450 MB

With conservative limits:
- 50 users * 2 bots * 5 websites * estimated content = Safe ✓
- Chat messages: 50 users * 2 bots * 500 msgs = 50,000 msgs/month ✓

RECOMMENDED FREE TIER LIMITS PER USER:
======================================
- 2 Bots maximum
- 5 Documents per bot (PDF/TXT/MD)
- 3 Websites per bot (scraped pages)
- 500 Chat messages per bot per month
- 25 MB storage per bot
- 50 MB total storage per user
"""

from typing import Dict, Any
from enum import Enum


class PlanType(str, Enum):
    FREE = "free"
    STARTER = "starter"  # Future paid tier
    PRO = "pro"          # Future paid tier
    ENTERPRISE = "enterprise"  # Future paid tier


# =============================================================================
# FREE TIER LIMITS - Optimized for Supabase 500MB Database + Free API Tiers
# =============================================================================

FREE_TIER_LIMITS = {
    # -------------------------------------------------------------------------
    # USER LIMITS (Platform-wide)
    # -------------------------------------------------------------------------
    "max_users_total": 50,  # Total users platform can support on free tier
    
    # -------------------------------------------------------------------------
    # BOT LIMITS (Per User)
    # -------------------------------------------------------------------------
    "max_bots_per_user": 2,  # Maximum bots a free user can create
    "max_active_bots_per_user": 2,  # Maximum active bots at once
    
    # -------------------------------------------------------------------------
    # DOCUMENT/KNOWLEDGE BASE LIMITS (Per Bot)
    # -------------------------------------------------------------------------
    "max_documents_per_bot": 5,  # Maximum document files per bot (PDF/TXT/MD/DOCX)
    "max_document_size_mb": 2,  # Maximum size per document in MB
    "max_storage_per_bot_mb": 25,  # Total storage per bot (text + vectors) in MB
    "max_chunks_per_bot": 200,  # Maximum chunks per bot
    "max_total_storage_per_user_mb": 50,  # Total storage across all bots per user
    
    # -------------------------------------------------------------------------
    # WEBSITE SCRAPING & CRAWLING LIMITS (Per Bot)
    # -------------------------------------------------------------------------
    "max_websites_per_bot": 3,  # Maximum websites that can be scraped per bot
    "max_scrape_pages_per_website": 1,  # Pages to scrape per website (single page mode)
    "max_scrape_depth": 0,  # No link following in single-page mode
    "max_scraped_content_size_kb": 500,  # Max content size per scraped page
    
    # Site Crawling (Enterprise feature - multi-page with sitemap)
    "max_crawl_pages_per_site": 20,  # Max pages to crawl per site (with sitemap/link discovery)
    "max_crawl_depth": 2,  # Maximum link depth for crawling
    "max_crawl_content_size_kb": 1500,  # Max combined content from all crawled pages (1.5 MB)
    
    # -------------------------------------------------------------------------
    # CHAT LIMITS (Per Bot per Month)
    # -------------------------------------------------------------------------
    "max_chat_messages_per_bot_monthly": 500,  # Messages per bot per month
    "max_chat_messages_per_user_monthly": 1000,  # Total messages across all bots
    "max_message_length": 2000,  # Maximum characters per user message
    "max_response_length": 4000,  # Maximum characters per AI response
    "max_chat_sessions_per_bot": 50,  # Active sessions per bot
    
    # -------------------------------------------------------------------------
    # RATE LIMITS (Requests per minute)
    # -------------------------------------------------------------------------
    "rate_limit_requests_per_minute": 20,  # API requests per minute per user
    "rate_limit_chat_per_minute": 10,  # Chat messages per minute per bot
    "rate_limit_embedding_per_minute": 5,  # Embedding requests per minute
    
    # -------------------------------------------------------------------------
    # FILE UPLOAD LIMITS
    # -------------------------------------------------------------------------
    "allowed_file_types": ["pdf", "txt", "md", "docx"],
    "max_file_upload_size_mb": 2,  # Per file
    "max_files_per_upload": 1,  # Files per single upload request
    
    # -------------------------------------------------------------------------
    # FLOW BUILDER LIMITS
    # -------------------------------------------------------------------------
    "max_nodes_per_flow": 15,  # Maximum nodes in a flow
    "max_edges_per_flow": 20,  # Maximum connections in a flow
}

# =============================================================================
# PLATFORM CAPACITY SUMMARY
# =============================================================================

PLATFORM_CAPACITY = {
    "database_size_mb": 500,
    "reserved_for_system_mb": 50,
    "available_for_users_mb": 450,
    
    # Estimated capacity with current limits
    "estimated_max_users": 50,
    "estimated_max_bots_total": 100,  # 50 users * 2 bots
    "estimated_max_documents_total": 500,  # 100 bots * 5 docs
    "estimated_max_websites_total": 300,  # 100 bots * 3 websites
    "estimated_max_chunks_total": 20000,  # 100 bots * 200 chunks
    "estimated_storage_per_chunk_kb": 6,  # text + vector
    "estimated_total_chunk_storage_mb": 120,  # 20000 * 6KB = ~120MB
    
    # Realistic capacity
    "realistic_max_users": 50,
    "realistic_max_concurrent_users": 25,
    
    # Monthly limits
    "monthly_chat_messages_capacity": 50000,  # 50 users * 2 bots * 500 msgs
    "monthly_api_calls_limit": 500000,  # Supabase free tier
    
    # External API limits
    "gemini_requests_per_day": 1500,
    "cohere_embedding_calls_per_month": 1000,
    "groq_requests_per_day": 14400,
}

# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def get_plan_limits(plan: PlanType = PlanType.FREE) -> Dict[str, Any]:
    """Get limits for a specific plan."""
    if plan == PlanType.FREE:
        return FREE_TIER_LIMITS.copy()
    # Future: Add other plan limits here
    return FREE_TIER_LIMITS.copy()


def get_limit(limit_name: str, plan: PlanType = PlanType.FREE) -> Any:
    """Get a specific limit value."""
    limits = get_plan_limits(plan)
    return limits.get(limit_name)


def format_storage_display(mb: float) -> str:
    """Format storage for display."""
    if mb >= 1024:
        return f"{mb / 1024:.2f} GB"
    return f"{mb:.2f} MB"


# =============================================================================
# USAGE CALCULATION HELPERS
# =============================================================================

def calculate_chunk_storage_kb(chunk_count: int, avg_text_size_bytes: int = 2000) -> float:
    """Calculate estimated storage for chunks in KB."""
    text_storage = (chunk_count * avg_text_size_bytes) / 1024  # KB
    vector_storage = (chunk_count * 1024 * 4) / 1024  # 1024 dims * 4 bytes = KB
    return text_storage + vector_storage


def calculate_remaining_capacity(current_users: int) -> Dict[str, Any]:
    """Calculate remaining platform capacity."""
    max_users = PLATFORM_CAPACITY["realistic_max_users"]
    remaining = max_users - current_users
    
    return {
        "current_users": current_users,
        "max_users": max_users,
        "remaining_user_slots": max(0, remaining),
        "capacity_percentage": round((current_users / max_users) * 100, 2),
        "can_accept_new_users": remaining > 0
    }


# =============================================================================
# LIMITS SUMMARY FOR DISPLAY
# =============================================================================

LIMITS_DISPLAY = {
    "free_tier": {
        "name": "Free Plan",
        "price": "$0/month",
        "features": [
            f"Up to {FREE_TIER_LIMITS['max_bots_per_user']} bots",
            f"Up to {FREE_TIER_LIMITS['max_documents_per_bot']} documents per bot",
            f"Up to {FREE_TIER_LIMITS['max_websites_per_bot']} websites per bot",
            f"Up to {FREE_TIER_LIMITS['max_storage_per_bot_mb']} MB storage per bot",
            f"{FREE_TIER_LIMITS['max_chat_messages_per_bot_monthly']} chat messages per bot/month",
            f"Up to {FREE_TIER_LIMITS['max_nodes_per_flow']} nodes in flow builder",
            "Community support",
        ],
        "limitations": [
            f"Rate limited to {FREE_TIER_LIMITS['rate_limit_requests_per_minute']} requests/minute",
            f"{FREE_TIER_LIMITS['max_file_upload_size_mb']} MB max file size",
            f"Max {FREE_TIER_LIMITS['max_message_length']} characters per message",
            "No deep website crawling",
            "Basic analytics only",
        ]
    }
}


# =============================================================================
# LIMITS FOR API RESPONSES
# =============================================================================

def get_user_limits_summary() -> Dict[str, Any]:
    """Get a summary of limits for displaying to users."""
    return {
        "plan": "Free",
        "bots": {
            "max_per_user": FREE_TIER_LIMITS["max_bots_per_user"],
            "max_active": FREE_TIER_LIMITS["max_active_bots_per_user"],
        },
        "knowledge_base": {
            "max_documents_per_bot": FREE_TIER_LIMITS["max_documents_per_bot"],
            "max_websites_per_bot": FREE_TIER_LIMITS["max_websites_per_bot"],
            "max_document_size_mb": FREE_TIER_LIMITS["max_document_size_mb"],
            "max_storage_per_bot_mb": FREE_TIER_LIMITS["max_storage_per_bot_mb"],
            "max_chunks_per_bot": FREE_TIER_LIMITS["max_chunks_per_bot"],
            "allowed_file_types": FREE_TIER_LIMITS["allowed_file_types"],
        },
        "chat": {
            "max_messages_per_bot_monthly": FREE_TIER_LIMITS["max_chat_messages_per_bot_monthly"],
            "max_messages_per_user_monthly": FREE_TIER_LIMITS["max_chat_messages_per_user_monthly"],
            "max_message_length": FREE_TIER_LIMITS["max_message_length"],
        },
        "rate_limits": {
            "requests_per_minute": FREE_TIER_LIMITS["rate_limit_requests_per_minute"],
            "chat_per_minute": FREE_TIER_LIMITS["rate_limit_chat_per_minute"],
        },
        "flow_builder": {
            "max_nodes": FREE_TIER_LIMITS["max_nodes_per_flow"],
            "max_edges": FREE_TIER_LIMITS["max_edges_per_flow"],
        }
    }

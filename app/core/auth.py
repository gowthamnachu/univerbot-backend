from fastapi import Depends, HTTPException, status, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Optional
from app.config import settings
from app.db import supabase_admin

security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """Verify JWT token and return current user."""
    token = credentials.credentials
    
    try:
        # Use Supabase client to verify the token
        response = supabase_admin.auth.get_user(token)
        
        if not response.user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials"
            )
        
        return {
            "id": response.user.id,
            "email": response.user.email
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials"
        )


async def verify_api_key(
    x_api_key: str = Header(..., alias="Authorization")
) -> dict:
    """Verify API key and return associated bot."""
    # Extract API key from header (format: "Bearer <api_key>")
    if x_api_key.startswith("Bearer "):
        api_key = x_api_key[7:]
    else:
        api_key = x_api_key
    
    # Look up bot by API key
    response = supabase_admin.table("bots").select("*").eq("api_key", api_key).execute()
    
    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key"
        )
    
    bot = response.data[0]
    
    # Debug logging to see what's retrieved
    print(f"=== BOT RETRIEVED ===")
    print(f"Bot ID: {bot.get('id')}")
    print(f"Bot Name: {bot.get('name')}")
    print(f"Bot Keys: {list(bot.keys())}")
    print(f"Has flow_data key: {'flow_data' in bot}")
    print(f"flow_data value: {bot.get('flow_data')}")
    print(f"flow_data type: {type(bot.get('flow_data'))}")
    
    if bot.get('flow_data'):
        print(f"✅ flow_data EXISTS")
        if isinstance(bot.get('flow_data'), dict):
            print(f"   - Type: dict")
            print(f"   - Keys: {list(bot.get('flow_data').keys())}")
            print(f"   - Has 'nodes': {'nodes' in bot.get('flow_data')}")
            print(f"   - Has 'edges': {'edges' in bot.get('flow_data')}")
            if 'nodes' in bot.get('flow_data'):
                nodes = bot.get('flow_data').get('nodes', [])
                print(f"   - Number of nodes: {len(nodes)}")
                if nodes:
                    print(f"   - First node: {nodes[0]}")
            if 'edges' in bot.get('flow_data'):
                edges = bot.get('flow_data').get('edges', [])
                print(f"   - Number of edges: {len(edges)}")
        else:
            print(f"   - Type: {type(bot.get('flow_data'))}")
            print(f"   - Value: {bot.get('flow_data')}")
    else:
        print(f"❌ flow_data is None/False/Empty")
    print(f"====================")
    
    if not bot.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bot is not active"
        )
    
    return bot


async def verify_bot_ownership(bot_id: str, user_id: str) -> dict:
    """Verify that user owns the specified bot."""
    response = supabase_admin.table("bots").select("*").eq("id", bot_id).eq("user_id", user_id).execute()
    
    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bot not found"
        )
    
    return response.data[0]

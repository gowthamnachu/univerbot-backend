from fastapi import APIRouter, Depends, HTTPException
from app.core.auth import verify_api_key, get_current_user
from app.db import supabase_admin
from app.models import ChatRequest, ChatResponse
from app.services.embeddings import generate_embeddings
from app.services.rag import query_similar_chunks
from app.services.llm import generate_response
from app.services.flow_executor import FlowExecutor

router = APIRouter()


@router.get("/{bot_id}/info")
async def get_bot_info(
    bot_id: str,
    bot: dict = Depends(verify_api_key)
):
    """Get bot info (name, appearance, etc.) using its API key."""
    if bot["id"] != bot_id:
        raise HTTPException(status_code=403, detail="API key does not match bot")
    
    # Default appearance settings
    default_appearance = {
        "primary_color": "#00E5FF",
        "secondary_color": "#00B8CC",
        "header_color": "#0a0f1a",
        "background_color": "#030617",
        "user_bubble_color": "#00E5FF",
        "bot_bubble_color": "#0a0f1a",
        "user_text_color": "#030617",
        "bot_text_color": "#ffffff",
        "avatar_type": "default",
        "avatar_url": None,
        "avatar_initials": None,
        "widget_icon_url": None,
        "loading_animation_url": None,
        "loading_position": "both",
        "chat_title": bot.get("name", "Chat Assistant"),
        "chat_subtitle": None,
        "loading_style": "skeleton",
        "button_style": "round",
        "position": "bottom-right"
    }
    
    # Merge with stored appearance settings
    stored_appearance = bot.get("appearance", {}) or {}
    appearance = {**default_appearance, **stored_appearance}
    
    return {
        "id": bot["id"],
        "name": bot.get("name", "Chat Assistant"),
        "appearance": appearance
    }


@router.post("/{bot_id}", response_model=ChatResponse)
async def chat_with_bot(
    bot_id: str,
    chat_request: ChatRequest,
    bot: dict = Depends(verify_api_key)
):
    """Chat with a bot using its API key."""
    # Verify bot_id matches the API key's bot
    if bot["id"] != bot_id:
        raise HTTPException(status_code=403, detail="API key does not match bot")
    
    try:
        # Get session state from database
        session_response = supabase_admin.table("chat_sessions").select("state").eq("session_id", chat_request.session_id).eq("bot_id", bot_id).execute()
        
        session_state = {}
        if session_response.data:
            session_state = session_response.data[0].get("state", {})
        
        # Validate session state against current flow structure
        # If session has a node ID that doesn't exist in the current flow, clear it
        if session_state.get("current_node_id") and bot.get("flow_data"):
            current_node_id = session_state.get("current_node_id")
            node_ids = [node["id"] for node in bot["flow_data"].get("nodes", [])]
            if current_node_id not in node_ids:
                print(f"⚠️ Clearing stale session: node '{current_node_id}' not in current flow")
                session_state = {}
                # Delete stale session from database
                supabase_admin.table("chat_sessions").delete().eq("session_id", chat_request.session_id).eq("bot_id", bot_id).execute()
        
        # First message is when session_state is empty (no flow executed yet) AND message is empty
        # OR when message is empty (requesting welcome/start of flow)
        is_first_message = (not session_state and not chat_request.message) or (not chat_request.message and session_state.get("current_node_id"))
        
        # If empty message with existing session, clear session to restart flow
        if not chat_request.message and session_state.get("current_node_id"):
            print(f"🔄 Empty message with existing session - restarting flow")
            session_state = {}
            supabase_admin.table("chat_sessions").delete().eq("session_id", chat_request.session_id).eq("bot_id", bot_id).execute()
        
        print(f"=== SESSION DEBUG ===")
        print(f"Session ID: {chat_request.session_id}")
        print(f"Message: '{chat_request.message}'")
        print(f"Session state: {session_state}")
        print(f"is_first_message: {is_first_message}")
        print(f"====================")
        
        # Fetch conversation history ONLY for current session (strict isolation)
        # Each session_id is unique and should never access other sessions' data
        history_response = supabase_admin.table("chat_messages")\
            .select("role, content, created_at")\
            .eq("bot_id", bot_id)\
            .eq("session_id", chat_request.session_id)\
            .order("created_at", desc=False)\
            .limit(10)\
            .execute()
        
        conversation_history = history_response.data or []
        
        # For new sessions (first message), ensure no old history bleeds through
        if is_first_message and len(conversation_history) > 0:
            print(f"⚠️ WARNING: New session has {len(conversation_history)} history messages - this should not happen")
            print(f"🧹 Clearing orphaned history for session {chat_request.session_id}")
            conversation_history = []
        
        # Use flow executor if flow_data exists
        if bot.get("flow_data") and bot["flow_data"].get("nodes"):
            print(f"=== FLOW DEBUG ===")
            print(f"Bot has flow_data with {len(bot['flow_data'].get('nodes', []))} nodes")
            for node in bot['flow_data'].get('nodes', [])[:3]:  # Print first 3 nodes
                print(f"Node: id={node.get('id')}, type={node.get('type')}, data={node.get('data')}")
            print(f"==================")
            
            executor = FlowExecutor(
                flow_data=bot["flow_data"],
                bot_id=bot_id,
                system_prompt=bot["system_prompt"]
            )
            
            # If this is the first message, show welcome message from start node
            if is_first_message:
                print("Getting welcome message...")
                response, new_session_state = await executor.get_welcome_message()
                print(f"Welcome message: {response}")
            else:
                print(f"Executing flow with message: {chat_request.message}")
                print(f"Session state: {session_state}")
                response, new_session_state = await executor.execute_flow(
                    user_message=chat_request.message,
                    session_state=session_state,
                    conversation_history=conversation_history
                )
                print(f"Flow response: {response}")
                print(f"New session state: {new_session_state}")
            
            # Update session state
            if new_session_state:
                supabase_admin.table("chat_sessions").upsert({
                    "session_id": chat_request.session_id,
                    "bot_id": bot_id,
                    "state": new_session_state
                }, on_conflict="session_id,bot_id").execute()
        else:
            # Fallback to default RAG + LLM
            # conversation_history already fetched above
            
            # Enhance vague queries with conversation context
            enhanced_query = chat_request.message
            if conversation_history and len(conversation_history) >= 2:
                # Detect explicit follow-up queries ONLY (not just short text)
                follow_up_phrases = ["more", "tell me more", "continue", "go on", "elaborate", "what else", "anything else", "keep going", "more info", "more details"]
                # Only enhance if it matches follow-up phrases, NOT just because it's short
                is_follow_up = any(phrase == chat_request.message.lower().strip() or phrase in chat_request.message.lower() for phrase in follow_up_phrases)
                
                if is_follow_up:
                    # Get last assistant message to understand context
                    last_assistant_msg = next((msg["content"] for msg in reversed(conversation_history) if msg["role"] == "assistant"), "")
                    if last_assistant_msg:
                        # Extract key topics from last response (first 200 chars)
                        context_snippet = last_assistant_msg[:200]
                        enhanced_query = f"{context_snippet}... {chat_request.message}"
                        print(f"🔍 Enhanced vague query: '{chat_request.message}' -> '{enhanced_query[:100]}...'")
            
            query_embedding = await generate_embeddings(enhanced_query)
            similar_chunks = await query_similar_chunks(bot_id, query_embedding, enhanced_query)
            context = "\n\n".join([chunk["content"] for chunk in similar_chunks])
            
            response = await generate_response(
                system_prompt=bot["system_prompt"],
                context=context,
                user_message=chat_request.message,
                conversation_history=conversation_history
            )
        
        # Store chat message
        supabase_admin.table("chat_messages").insert([
            {
                "bot_id": bot_id,
                "session_id": chat_request.session_id,
                "role": "user",
                "content": chat_request.message,
            },
            {
                "bot_id": bot_id,
                "session_id": chat_request.session_id,
                "role": "assistant",
                "content": response,
            }
        ]).execute()
        
        return ChatResponse(
            response=response,
            session_id=chat_request.session_id,
            sources=[]
        )
    except Exception as e:
        print(f"=== CHAT ERROR ===")
        print(f"Error: {str(e)}")
        print(f"Error type: {type(e)}")
        import traceback
        print(f"Traceback: {traceback.format_exc()}")
        print(f"==================")
        raise HTTPException(status_code=500, detail=f"Chat error: {str(e)}")


@router.post("/{bot_id}/preview", response_model=ChatResponse)
async def preview_chat(
    bot_id: str,
    chat_request: ChatRequest,
    current_user: dict = Depends(get_current_user)
):
    """Preview chat with a bot (for bot owners)."""
    # Verify ownership
    response = supabase_admin.table("bots").select("*").eq("id", bot_id).eq("user_id", current_user["id"]).execute()
    
    if not response.data:
        raise HTTPException(status_code=404, detail="Bot not found")
    
    bot = response.data[0]
    
    # Get conversation history (needed for both flow and fallback)
    history_response = supabase_admin.table("chat_messages").select("role, content").eq("bot_id", bot_id).eq("session_id", chat_request.session_id).order("created_at", desc=False).execute()
    conversation_history = history_response.data or []
    
    # Get session state
    session_response = supabase_admin.table("chat_sessions").select("state").eq("session_id", chat_request.session_id).eq("bot_id", bot_id).execute()
    
    session_state = {}
    if session_response.data:
        session_state = session_response.data[0].get("state", {})
    
    # Use flow executor if flow_data exists
    if bot.get("flow_data") and bot["flow_data"].get("nodes"):
        executor = FlowExecutor(
            flow_data=bot["flow_data"],
            bot_id=bot_id,
            system_prompt=bot["system_prompt"]
        )
        
        response_text, new_session_state = await executor.execute_flow(
            user_message=chat_request.message,
            session_state=session_state,
            conversation_history=conversation_history
        )
        
        # Update session state
        if new_session_state:
            supabase_admin.table("chat_sessions").upsert({
                "session_id": chat_request.session_id,
                "bot_id": bot_id,
                "state": new_session_state
            }).execute()
    else:
        # Fallback to default RAG + LLM
        query_embedding = await generate_embeddings(chat_request.message)
        similar_chunks = await query_similar_chunks(bot_id, query_embedding)
        context = "\n\n".join([chunk["content"] for chunk in similar_chunks])
        
        response_text = await generate_response(
            system_prompt=bot["system_prompt"],
            context=context,
            user_message=chat_request.message,
            conversation_history=conversation_history
        )
    
    return ChatResponse(
        response=response_text,
        session_id=chat_request.session_id,
        sources=[]
    )


@router.delete("/{bot_id}/sessions/{session_id}")
async def delete_session(
    bot_id: str,
    session_id: str,
    bot: dict = Depends(verify_api_key)
):
    """Delete a specific session and all its messages."""
    if bot["id"] != bot_id:
        raise HTTPException(status_code=403, detail="API key does not match bot")
    
    try:
        # Delete all messages for this session
        supabase_admin.table("chat_messages")\
            .delete()\
            .eq("bot_id", bot_id)\
            .eq("session_id", session_id)\
            .execute()
        
        # Delete session state
        supabase_admin.table("chat_sessions")\
            .delete()\
            .eq("bot_id", bot_id)\
            .eq("session_id", session_id)\
            .execute()
        
        return {"message": f"Session {session_id} deleted successfully"}
    except Exception as e:
        print(f"Error deleting session: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete session: {str(e)}")


@router.delete("/{bot_id}/sessions")
async def delete_old_sessions(
    bot_id: str,
    days_old: int = 7,
    bot: dict = Depends(verify_api_key)
):
    """Delete sessions older than specified days."""
    if bot["id"] != bot_id:
        raise HTTPException(status_code=403, detail="API key does not match bot")
    
    try:
        from datetime import datetime, timedelta
        cutoff_date = datetime.now() - timedelta(days=days_old)
        
        # Get old session IDs
        old_sessions = supabase_admin.table("chat_sessions")\
            .select("session_id")\
            .eq("bot_id", bot_id)\
            .lt("updated_at", cutoff_date.isoformat())\
            .execute()
        
        session_ids = [s["session_id"] for s in (old_sessions.data or [])]
        
        if session_ids:
            # Delete messages for old sessions
            for sid in session_ids:
                supabase_admin.table("chat_messages")\
                    .delete()\
                    .eq("bot_id", bot_id)\
                    .eq("session_id", sid)\
                    .execute()
            
            # Delete old sessions
            supabase_admin.table("chat_sessions")\
                .delete()\
                .eq("bot_id", bot_id)\
                .lt("updated_at", cutoff_date.isoformat())\
                .execute()
        
        return {
            "message": f"Deleted {len(session_ids)} sessions older than {days_old} days",
            "deleted_count": len(session_ids)
        }
    except Exception as e:
        print(f"Error deleting old sessions: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete old sessions: {str(e)}")


@router.get("/{bot_id}/history/{session_id}")
async def get_chat_history(
    bot_id: str,
    session_id: str,
    bot: dict = Depends(verify_api_key)
):
    """Get chat history for a session."""
    if bot["id"] != bot_id:
        raise HTTPException(status_code=403, detail="API key does not match bot")
    
    response = supabase_admin.table("chat_messages").select("*").eq("bot_id", bot_id).eq("session_id", session_id).order("created_at", desc=False).execute()
    
    return response.data or []

"""Flow execution service for processing conversation flows."""

from typing import Dict, List, Any, Optional
from app.services.embeddings import generate_embeddings
from app.services.rag import query_similar_chunks
from app.services.llm import generate_response
from app.services.simple_responses import get_simple_response


class FlowExecutor:
    """Execute conversation flows from the flow builder."""
    
    def __init__(self, flow_data: Dict[str, Any], bot_id: str, system_prompt: str):
        """
        Initialize flow executor.
        
        Args:
            flow_data: Flow data with nodes and edges
            bot_id: Bot ID for RAG queries
            system_prompt: Bot's system prompt
        """
        self.nodes = {node["id"]: node for node in flow_data.get("nodes", [])}
        self.edges = flow_data.get("edges", [])
        self.bot_id = bot_id
        self.system_prompt = system_prompt
        self.conversation_history = []  # Initialize conversation history
        
        print(f"=== FLOW EXECUTOR INIT ===")
        print(f"FlowExecutor initialized with {len(self.nodes)} nodes")
        print(f"Node types: {[node.get('type') for node in self.nodes.values()]}")
        print(f"Node details:")
        for node_id, node in self.nodes.items():
            print(f"  - {node_id}: type={node.get('type')}, data={node.get('data')}")
        print(f"Edges: {len(self.edges)} connections")
        for edge in self.edges:
            print(f"  - {edge.get('source')} -> {edge.get('target')}")
        print(f"==========================")
        
        # Build edge mapping for quick lookups
        self.outgoing_edges = {}
        for edge in self.edges:
            source = edge.get("source")
            if source not in self.outgoing_edges:
                self.outgoing_edges[source] = []
            self.outgoing_edges[source].append(edge)
    
    def find_start_node(self) -> Optional[Dict]:
        """Find the start node in the flow."""
        for node in self.nodes.values():
            if node.get("type") == "start":
                return node
        return None
    
    async def get_welcome_message(self) -> tuple[str, Dict]:
        """Get the initial welcome message from the start node."""
        print("=== GET WELCOME MESSAGE ===")
        start_node = self.find_start_node()
        if not start_node:
            print("❌ No start node found!")
            return "", {}
        
        print(f"✅ Found start node: {start_node['id']}")
        
        # Check if there's a message node right after start
        next_node = self.get_next_node(start_node["id"])
        print(f"Next node after start: {next_node}")
        
        if next_node and next_node.get("type") == "message":
            # Get message content from the message node
            message_content = next_node.get("data", {}).get("message", "")
            welcome_msg = message_content if message_content else ""
            print(f"📨 Welcome message from message node: '{welcome_msg}'")
            
            # Move to the node after the message node (likely chat input)
            after_message = self.get_next_node(next_node["id"])
            next_node_id = after_message["id"] if after_message else None
            print(f"Setting next node ID to: {next_node_id}")
        else:
            # No message node - don't send any welcome message, go directly to next node
            welcome_msg = ""
            next_node_id = next_node["id"] if next_node else None
            print(f"📭 No message node - starting directly at: {next_node_id}")
        
        print(f"=== RETURNING: msg='{welcome_msg}', state={{'current_node_id': '{next_node_id}'}} ===")
        return welcome_msg, {"current_node_id": next_node_id}
    
    def get_next_node(self, current_node_id: str, user_input: Optional[str] = None) -> Optional[Dict]:
        """Get the next node based on current node and user input."""
        edges = self.outgoing_edges.get(current_node_id, [])
        
        if not edges:
            return None
        
        # For condition nodes, evaluate the condition
        current_node = self.nodes.get(current_node_id)
        if current_node and current_node.get("type") in ["conditionNode", "condition"]:
            # Simple keyword matching for conditions
            condition_data = current_node.get("data", {})
            condition = condition_data.get("condition", "").lower()
            
            if user_input and condition in user_input.lower():
                # Take the "true" path (first edge)
                if edges:
                    return self.nodes.get(edges[0].get("target"))
            else:
                # Take the "false" path (second edge if exists)
                if len(edges) > 1:
                    return self.nodes.get(edges[1].get("target"))
        
        # For other nodes, just follow the first edge
        if edges:
            return self.nodes.get(edges[0].get("target"))
        
        return None
    
    async def execute_node(self, node: Dict, user_message: str, context: str = "") -> str:
        """Execute a single node and return its output."""
        node_type = node.get("type")
        node_data = node.get("data", {})
        
        print(f"=== EXECUTING NODE ===")
        print(f"Node ID: {node.get('id')}")
        print(f"Node Type: {node_type}")
        print(f"Node Data: {node_data}")
        print(f"User Message: {user_message}")
        print(f"=====================")        
        # === INPUT VALIDATION & PREPROCESSING ===
        # Handle edge cases for user input
        if not user_message or not user_message.strip():
            return "I didn't receive your message. Please try again."
        
        # Sanitize input: remove excessive whitespace, control characters
        user_message = ' '.join(user_message.split())
        user_message = ''.join(char for char in user_message if char.isprintable() or char.isspace())
        
        # Limit query length to prevent abuse (max 1000 characters)
        MAX_QUERY_LENGTH = 1000
        if len(user_message) > MAX_QUERY_LENGTH:
            user_message = user_message[:MAX_QUERY_LENGTH]
            print(f"⚠️ Query truncated to {MAX_QUERY_LENGTH} characters")
        
        # Check for potential injection attempts
        suspicious_patterns = ['<script', 'javascript:', 'onerror=', 'onclick=', 'eval(', 'exec(']
        if any(pattern in user_message.lower() for pattern in suspicious_patterns):
            print(f"🚨 Suspicious input detected: {user_message[:50]}...")
            return "I'm sorry, I cannot process that type of input. Please rephrase your question."        
        if node_type == "start":
            return node_data.get("label", "Welcome!")
        
        elif node_type == "message":
            message_content = node_data.get("message", "Hello!")
            print(f"Returning message: {message_content}")
            return message_content
        
        elif node_type == "chatInput":
            # Just acknowledge receiving input
            return ""
        
        elif node_type == "aiResponse":
            # Check for simple patterns first to save tokens
            simple_response = get_simple_response(user_message)
            print(f"🔍 Checking simple response for: '{user_message}'")
            print(f"Simple response result: {simple_response}")
            if simple_response:
                print(f"✅ Returning simple response: {simple_response}")
                return simple_response
            
            print(f"⚙️ No simple pattern match, using RAG + LLM...")
            
            # === INTELLIGENT RAG SYSTEM ===
            # Handles multiple query types:
            # 1. Follow-up queries ("give me more") - Enhances with previous conversation context
            # 2. Relationship queries ("connection between X and Y") - Multi-entity keyword search
            # 3. Comparison queries ("difference between X and Y") - Multi-entity analysis
            # 4. List queries ("what are the features") - Comprehensive retrieval
            # 5. Single-word queries ("gowthamnachu") - Hybrid keyword + vector search
            # 6. Regular queries - Standard vector similarity search
            
            # Use RAG + LLM for complex queries
            node_data_get = node_data.get
            prompt = node_data_get("prompt") or self.system_prompt
            use_kb = node_data_get("useKnowledgeBase", True)
            input_variable = node_data_get("inputVariable", "user_question")  # Store if needed for variables
            
            try:
                import asyncio
                from datetime import datetime
                
                start_time = datetime.now()
                print(f"📊 [START] Processing query: '{user_message}'")
                
                # === QUERY PREPROCESSING FOR BETTER SEMANTIC MATCHING ===
                # Step 1: Normalize query
                normalized_query = user_message.strip()
                
                # Step 2: Remove filler words (don't affect semantic meaning)
                filler_words = ['um', 'uh', 'like', 'you know', 'i mean', 'well', 'so', 'actually']
                for filler in filler_words:
                    # Case-insensitive replacement
                    import re
                    normalized_query = re.sub(r'\b' + re.escape(filler) + r'\b', '', normalized_query, flags=re.IGNORECASE)
                
                # Step 3: Clean extra spaces
                normalized_query = ' '.join(normalized_query.split())
                
                # Step 4: Fix common typos/variations that affect embeddings
                # Common patterns: pramaanid -> pramaan id, gowthamnachu -> gowtham nachu
                # Keep the normalized form for better semantic matching
                
                # Step 5: Expand abbreviations (improves embedding quality)
                abbreviations = {
                    r'\bdr\b': 'doctor',
                    r'\bmr\b': 'mister',
                    r'\bvs\b': 'versus',
                    r'\betc\b': 'etcetera',
                    r'\be\.g\.\b': 'for example',
                    r'\bi\.e\.\b': 'that is'
                }
                for abbr, full in abbreviations.items():
                    normalized_query = re.sub(abbr, full, normalized_query, flags=re.IGNORECASE)
                
                # Step 6: Remove excessive punctuation (but keep meaningful ones)
                normalized_query = re.sub(r'([!?.])\1+', r'\1', normalized_query)  # !!! -> !
                
                print(f"🔧 Preprocessed query: '{normalized_query}'")
                if normalized_query != user_message.strip():
                    print(f"   Original: '{user_message.strip()}'")
                    print(f"   → Normalized: '{normalized_query}'")
                
                # Log query characteristics for monitoring
                query_stats = {
                    'original_length': len(user_message),
                    'normalized_length': len(normalized_query),
                    'word_count': len(normalized_query.split()),
                    'has_numbers': any(char.isdigit() for char in normalized_query),
                    'has_special_chars': any(not char.isalnum() and not char.isspace() for char in normalized_query),
                    'preprocessing_applied': normalized_query != user_message.strip()
                }
                print(f"📊 Query stats: {query_stats}")
                
                # === CONTEXT ENHANCEMENT FOR FOLLOW-UP QUERIES ===
                # Use the PREPROCESSED query as the base for further enhancement
                query_for_rag = normalized_query  # Start with preprocessed query, not original!
                
                if self.conversation_history and len(self.conversation_history) >= 2:
                    # Detect explicit follow-up queries ONLY (not just short text)
                    follow_up_phrases = ["more", "tell me more", "continue", "go on", "elaborate", "what else", "anything else", "keep going", "more info", "more details"]
                    # Only enhance if it matches follow-up phrases, NOT just because it's short
                    is_follow_up = any(phrase == normalized_query.lower().strip() or phrase in normalized_query.lower() for phrase in follow_up_phrases)
                    
                    if is_follow_up:
                        # Get last assistant message to understand context
                        last_assistant_msg = next((msg["content"] for msg in reversed(self.conversation_history) if msg["role"] == "assistant"), "")
                        if last_assistant_msg:
                            # Extract key topics from last response (first 100 chars for focused context)
                            context_snippet = last_assistant_msg[:100].strip()
                            # Combine context with query for better RAG search
                            query_for_rag = f"{context_snippet} {normalized_query}"
                            print(f"🔍 Enhanced follow-up query with context: '{query_for_rag[:150]}...'")
                
                # === GENERATE EMBEDDINGS FROM PREPROCESSED QUERY ===
                print(f"🧬 Generating embeddings for preprocessed query: '{query_for_rag[:100]}...'")
                query_embedding = await generate_embeddings(query_for_rag)
                print(f"📊 Embedding generated, length: {len(query_embedding) if query_embedding else 0}")
                print(f"📊 Querying similar chunks for bot_id: {self.bot_id}")
                
                # Detect query types for appropriate search strategy
                relationship_words = ["connection", "relation", "relationship", "link", "between", "and"]
                comparison_words = ["difference", "compare", "versus", "vs", "different"]
                list_words = ["list", "what are", "features", "benefits", "advantages", "types of"]
                
                # Detect single-word OR proper name queries (e.g., "gowthamnachu", "gowtham nachu", "John Doe")
                words = user_message.strip().split()
                is_single_word = len(words) == 1 and len(user_message.strip()) > 3
                # Detect proper names: 1-3 words, no common question words, mostly capitalized or all lowercase short phrases
                is_proper_name = (
                    len(words) <= 3 and 
                    len(user_message) < 30 and
                    not any(q in user_message.lower() for q in ["what", "how", "why", "when", "where", "who", "is", "are", "does", "do", "can", "tell", "show", "give"])
                )
                
                is_relationship_query = any(word in user_message.lower() for word in relationship_words) and " and " in user_message.lower()
                is_comparison_query = any(word in user_message.lower() for word in comparison_words) and " and " in user_message.lower()
                is_list_query = any(phrase in user_message.lower() for phrase in list_words)
                
                if is_relationship_query or is_comparison_query:
                    query_type = "Relationship" if is_relationship_query else "Comparison"
                    print(f"🔗 {query_type} query detected: '{normalized_query}'")
                    # Extract entity names (words that might be proper nouns)
                    words = normalized_query.lower().replace("?", "").split()
                    # Find words between "between" and "and", or after key relationship words
                    potential_entities = []
                    for i, word in enumerate(words):
                        if len(word) > 3 and word not in relationship_words and word not in ["there", "any", "is", "the", "what", "how", "does"]:
                            potential_entities.append(word)
                    
                    if len(potential_entities) >= 2:
                        # Search for chunks containing ANY of the entities (use preprocessed query)
                        search_query = " ".join(potential_entities[:3])  # Use up to 3 entities
                        print(f"🔗 Searching for entities: {potential_entities[:3]}")
                        from app.services.rag import keyword_search_chunks
                        keyword_results = await keyword_search_chunks(self.bot_id, search_query, top_k=7)
                        vector_results = await query_similar_chunks(self.bot_id, query_embedding, query_text=query_for_rag)
                        
                        # Combine results
                        seen_ids = {r["id"] for r in keyword_results}
                        for r in vector_results:
                            if r["id"] not in seen_ids and len(keyword_results) < 7:
                                keyword_results.append(r)
                                seen_ids.add(r["id"])
                        similar_chunks = keyword_results if keyword_results else vector_results
                        print(f"🔗 {query_type} search: {len(similar_chunks)} results")
                    else:
                        similar_chunks = await query_similar_chunks(self.bot_id, query_embedding, query_text=query_for_rag)
                # For list-type queries, get more chunks for comprehensive answers
                elif is_list_query:
                    print(f"📋 List query detected: '{user_message}' - retrieving comprehensive results")
                    similar_chunks = await query_similar_chunks(self.bot_id, query_embedding, query_text=query_for_rag)
                    # For list queries, we might want more results
                    if similar_chunks and len(similar_chunks) < 5:
                        from app.services.rag import keyword_search_chunks
                        keyword_results = await keyword_search_chunks(self.bot_id, user_message, top_k=5)
                        seen_ids = {r["id"] for r in similar_chunks}
                        for r in keyword_results:
                            if r["id"] not in seen_ids and len(similar_chunks) < 7:
                                similar_chunks.append(r)
                                seen_ids.add(r["id"])
                        print(f"📋 Enhanced list search: {len(similar_chunks)} results")
                # For single-word queries OR proper name queries (likely names or specific terms), prioritize keyword search
                elif is_single_word or is_proper_name:
                    print(f"🔍 Single-word/name query detected: '{normalized_query}' - using hybrid keyword+vector search")
                    # Do keyword search first for exact matches (use both original and normalized for better matching)
                    from app.services.rag import keyword_search_chunks
                    # Search with normalized query for better matching
                    keyword_results = await keyword_search_chunks(self.bot_id, normalized_query, top_k=5)
                    vector_results = await query_similar_chunks(self.bot_id, query_embedding, query_text=query_for_rag)
                    
                    # Combine: prioritize keyword matches, then add vector results
                    seen_ids = {r["id"] for r in keyword_results}
                    for r in vector_results:
                        if r["id"] not in seen_ids and len(keyword_results) < 7:
                            keyword_results.append(r)
                            seen_ids.add(r["id"])
                    similar_chunks = keyword_results if keyword_results else vector_results
                    print(f"🔍 Hybrid search: {len(similar_chunks)} results (keyword-first)")
                else:
                    similar_chunks = await query_similar_chunks(self.bot_id, query_embedding, query_text=query_for_rag)
                
                print(f"📊 RAG Results: {len(similar_chunks) if similar_chunks else 0} chunks found")
                
                # Log all chunk similarities for debugging
                if similar_chunks:
                    print(f"📊 Chunk similarities:")
                    for i, chunk in enumerate(similar_chunks[:5]):  # Show top 5
                        print(f"   {i+1}. Similarity: {chunk.get('similarity', 0):.4f} | Content preview: {chunk.get('content', '')[:100]}...")
                
                # Check if we have relevant information (similarity threshold)
                SIMILARITY_THRESHOLD = 0.35  # Balanced threshold for good relevance
                
                # Check if knowledge base has any content
                has_kb_content = similar_chunks and len(similar_chunks) > 0
                has_relevant_content = has_kb_content and similar_chunks[0].get("similarity", 0) >= SIMILARITY_THRESHOLD
                print(f"📊 has_kb_content: {has_kb_content}, has_relevant_content: {has_relevant_content}")
                if has_relevant_content:
                    print(f"📊 Top similarity score: {similar_chunks[0].get('similarity', 0):.2f}")
                
                if not has_kb_content:
                    # No knowledge base documents at all
                    print("📚 No knowledge base documents found")
                    if use_kb:
                        return "I don't have information about that in my knowledge base. Please ask questions related to the documents I've been trained on."
                    else:
                        # If KB not required, use LLM only
                        response = await generate_response(
                            system_prompt=f"{prompt}\n\nYou are a helpful assistant. Be friendly and conversational.",
                            context="",
                            user_message=user_message
                        )
                        return response
                elif not has_relevant_content:
                    # Has KB but no relevant content for this query
                    if use_kb:
                        print(f"📚 Knowledge base exists but no relevant content (similarity: {similar_chunks[0].get('similarity', 0):.2f} < {SIMILARITY_THRESHOLD})")
                        return "I don't have information about that in my knowledge base. Please ask questions related to the documents I've been trained on."
                    else:
                        # If KB not required, use LLM only
                        context = ""
                else:
                    # We have relevant information
                    context = "\n\n".join([chunk["content"] for chunk in similar_chunks])
                    print(f"📚 Found {len(similar_chunks)} relevant chunks from knowledge base")
                    print(f"📝 Context length: {len(context)} characters")
                    print(f"📝 Context preview (first 500 chars): {context[:500]}")
                
                # Generate AI response with context
                if has_relevant_content:
                    enhanced_prompt = f"""{prompt}

IMPORTANT: You must ONLY answer based on the context provided below. If the context doesn't contain relevant information to answer the question, respond with: "I don't have information about that in my knowledge base."

Do NOT use your general knowledge. ONLY use the provided context."""
                else:
                    enhanced_prompt = prompt
                
                response = await generate_response(
                    system_prompt=enhanced_prompt,
                    context=context if has_relevant_content else "",
                    user_message=user_message,
                    conversation_history=self.conversation_history
                )
                
                # === RESPONSE VALIDATION & QUALITY CHECKS ===
                if not response or not response.strip():
                    print("⚠️ Empty response from LLM, using fallback")
                    return "I apologize, but I'm having trouble generating a response. Please try rephrasing your question."
                
                # Check response length (too short might indicate error)
                if len(response.strip()) < 10 and has_relevant_content:
                    print(f"⚠️ Suspiciously short response: '{response}'")
                
                # Remove any remaining markdown artifacts
                response = response.replace('```', '').replace('**', '').replace('__', '')
                
                # Log performance metrics
                elapsed_time = (datetime.now() - start_time).total_seconds()
                print(f"✅ [COMPLETE] Response generated in {elapsed_time:.2f}s")
                print(f"📝 Response length: {len(response)} chars, {len(response.split())} words")
                
                return response.strip()
            except asyncio.TimeoutError:
                print(f"⏱️ TIMEOUT: Request exceeded time limit")
                return "I'm taking too long to process this. Please try a simpler question or try again later."
            except ValueError as ve:
                print(f"⚠️ VALUE ERROR: {ve}")
                return "I encountered an issue understanding your question. Could you rephrase it?"
            except ConnectionError as ce:
                print(f"🔌 CONNECTION ERROR: {ce}")
                return "I'm having trouble connecting to my knowledge base. Please try again in a moment."
            except Exception as e:
                # Log detailed error for debugging
                import traceback
                error_trace = traceback.format_exc()
                print(f"❌ UNEXPECTED ERROR in aiResponse node: {e}")
                print(f"Stack trace: {error_trace[:500]}...")  # Truncate for readability
                
                # Try fallback: LLM without context
                try:
                    print("🔄 Attempting fallback: LLM without RAG...")
                    response = await generate_response(
                        system_prompt=prompt,
                        context="",
                        user_message=user_message,
                        conversation_history=self.conversation_history
                    )
                    print("✅ Fallback response generated successfully")
                    return response
                except Exception as llm_error:
                    print(f"❌ FALLBACK FAILED: {llm_error}")
                    # Ultimate fallback: graceful error message
                    return "I apologize, but I'm experiencing technical difficulties right now. Please try again later or contact support if this issue persists."
        
        elif node_type == "condition":
            # Conditions don't produce output, they route to next nodes
            return ""
        
        return "I'm here to help!"
    
    async def execute_flow(self, user_message: str, session_state: Optional[Dict] = None, conversation_history: Optional[list] = None) -> tuple[str, Dict]:
        """
        Execute the flow with user message.
        
        Args:
            user_message: User's input message
            session_state: Current session state (current_node_id, etc.)
            conversation_history: Previous conversation messages for context
            
        Returns:
            Tuple of (response_message, updated_session_state)
        """
        # Store conversation history for use in nodes
        self.conversation_history = conversation_history or []
        
        if not self.nodes:
            # No flow defined, use default RAG behavior
            try:
                return await self._default_response(user_message), {}
            except Exception as e:
                return "I'm having trouble accessing my knowledge base. Please try again later.", {}
        
        # Initialize or get session state
        if not session_state:
            session_state = {}
        
        current_node_id = session_state.get("current_node_id")
        
        # Validate that the current node exists in the flow
        # If not, the flow was updated and we need to restart
        if current_node_id and current_node_id not in self.nodes:
            print(f"⚠️ WARNING: Session has stale node ID '{current_node_id}' that doesn't exist in current flow")
            print(f"Available node IDs: {list(self.nodes.keys())}")
            print(f"Restarting flow from beginning...")
            current_node_id = None  # Reset to start fresh
        
        # If no current node, this shouldn't happen in normal flow (welcome message handles this)
        # But handle it gracefully
        if not current_node_id:
            start_node = self.find_start_node()
            if not start_node:
                return await self._default_response(user_message), {}
            
            # Move to first node after start
            next_node = self.get_next_node(start_node["id"])
            next_node_id = next_node["id"] if next_node else None
            
            # If first node is a message node, skip to next (chat input)
            if next_node and next_node.get("type") == "message":
                next_next = self.get_next_node(next_node["id"])
                next_node_id = next_next["id"] if next_next else None
            
            return "Please send your message.", {"current_node_id": next_node_id}
        
        # Get current node
        current_node = self.nodes.get(current_node_id)
        if not current_node:
            print(f"❌ ERROR: Could not find node with ID '{current_node_id}'")
            return await self._default_response(user_message), {}
        
        current_type = current_node.get("type")
        
        # If we're at a chatInput node, user has sent their message
        # Now we need to process it with the next node (likely aiResponse)
        if current_type == "chatInput":
            # Move to the next node to process the user's message
            next_node = self.get_next_node(current_node_id, user_message)
            
            if not next_node:
                # No next node, use default response
                return await self._default_response(user_message), {}
            
            # Execute the next node (AI Response) with user's message
            response = await self.execute_node(next_node, user_message)
            
            # After AI response, check where to go next
            # Typically loops back to chat input for continuous conversation
            after_response = self.get_next_node(next_node["id"], user_message)
            next_node_id = after_response["id"] if after_response else current_node_id  # Loop back to chat
            
            return response, {"current_node_id": next_node_id}
        
        # If we're at any other node type, execute it and move forward
        response = await self.execute_node(current_node, user_message)
        
        # Move to next node
        next_node = self.get_next_node(current_node_id, user_message)
        next_node_id = next_node["id"] if next_node else None
        
        # If current node produced no output and there's a next node, execute next
        if not response and next_node:
            response = await self.execute_node(next_node, user_message)
            next_next = self.get_next_node(next_node["id"], user_message)
            next_node_id = next_next["id"] if next_next else None
        
        return response or "I'm here to help!", {"current_node_id": next_node_id}
    
    async def _default_response(self, user_message: str) -> str:
        """Fallback to default RAG + LLM response."""
        try:
            # Enhance vague queries with conversation context
            query_for_rag = user_message
            if self.conversation_history and len(self.conversation_history) >= 2:
                # Detect explicit follow-up queries ONLY (not just short text)
                follow_up_phrases = ["more", "tell me more", "continue", "go on", "elaborate", "what else", "anything else", "keep going", "more info", "more details"]
                # Only enhance if it matches follow-up phrases, NOT just because it's short
                is_follow_up = any(phrase == user_message.lower().strip() or phrase in user_message.lower() for phrase in follow_up_phrases)
                
                if is_follow_up:
                    # Get last assistant message to understand context
                    last_assistant_msg = next((msg["content"] for msg in reversed(self.conversation_history) if msg["role"] == "assistant"), "")
                    if last_assistant_msg:
                        # Extract key topics from last response (first 100 chars for focused context)
                        context_snippet = last_assistant_msg[:100].strip()
                        # Combine context with query for better RAG search
                        query_for_rag = f"{context_snippet} {user_message}"
                        print(f"🔍 Default response - Enhanced vague query: '{user_message}' -> '{query_for_rag[:150]}...'")
            
            query_embedding = await generate_embeddings(query_for_rag)
            
            # Detect single-word OR proper name queries
            words = user_message.strip().split()
            is_single_word = len(words) == 1 and len(user_message.strip()) > 3
            is_proper_name = (
                len(words) <= 3 and 
                len(user_message) < 30 and
                not any(q in user_message.lower() for q in ["what", "how", "why", "when", "where", "who", "is", "are", "does", "do", "can", "tell", "show", "give"])
            )
            
            # For single-word queries OR proper name queries, prioritize keyword search
            if is_single_word or is_proper_name:
                print(f"🔍 Default response - Name query: '{user_message}' - using hybrid search")
                from app.services.rag import keyword_search_chunks
                keyword_results = await keyword_search_chunks(self.bot_id, user_message, top_k=5)
                vector_results = await query_similar_chunks(self.bot_id, query_embedding, query_text=query_for_rag)
                
                # Combine: prioritize keyword matches, then add vector results
                seen_ids = {r["id"] for r in keyword_results}
                for r in vector_results:
                    if r["id"] not in seen_ids and len(keyword_results) < 7:
                        keyword_results.append(r)
                        seen_ids.add(r["id"])
                similar_chunks = keyword_results if keyword_results else vector_results
            else:
                similar_chunks = await query_similar_chunks(self.bot_id, query_embedding, query_text=query_for_rag)
            
            # Check similarity threshold
            SIMILARITY_THRESHOLD = 0.35  # Balanced threshold matching aiResponse node
            
            if not similar_chunks or (similar_chunks and similar_chunks[0].get("similarity", 0) < SIMILARITY_THRESHOLD):
                return "I don't have information about that in my knowledge base. Please ask questions related to the documents I've been trained on."
            
            context = "\n\n".join([chunk["content"] for chunk in similar_chunks])
            
            enhanced_prompt = f"""{self.system_prompt}

IMPORTANT: You must ONLY answer based on the context provided below. If the context doesn't contain relevant information to answer the question, respond with: "I don't have information about that in my knowledge base."

Do NOT use your general knowledge. ONLY use the provided context."""
            
            response = await generate_response(
                system_prompt=enhanced_prompt,
                context=context,
                user_message=user_message
            )
            return response
        except Exception as e:
            # If RAG fails, try LLM only
            print(f"RAG failed, using LLM only: {e}")
            try:
                response = await generate_response(
                    system_prompt=self.system_prompt,
                    context="",
                    user_message=user_message
                )
                return response
            except Exception as llm_error:
                print(f"LLM also failed: {llm_error}")
                raise

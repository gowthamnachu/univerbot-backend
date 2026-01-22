import google.generativeai as genai
from groq import Groq
from cerebras.cloud.sdk import Cerebras

from app.config import settings

# Configure Cerebras (primary)
cerebras_client = None
if settings.cerebras_api_key:
    cerebras_client = Cerebras(api_key=settings.cerebras_api_key)

# Configure Gemini (fallback 1)
genai.configure(api_key=settings.gemini_api_key)

# Configure Groq (fallback 2)
groq_client = None
if settings.groq_api_key:
    groq_client = Groq(api_key=settings.groq_api_key)


async def generate_response(
    system_prompt: str,
    context: str,
    user_message: str,
    conversation_history: list = None,
    use_fallback: bool = False
) -> str:
    """Generate a response using the LLM with conversation history.
    
    Args:
        system_prompt: System-level instructions for the LLM
        context: Knowledge base context (RAG results)
        user_message: User's query
        conversation_history: Previous conversation messages
        use_fallback: Whether to skip Cerebras and go directly to Gemini
        
    Returns:
        Generated response text
        
    Raises:
        Exception: If all LLM providers fail
    """
    from datetime import datetime
    start_time = datetime.now()
    
    # Input validation
    if not user_message or not user_message.strip():
        raise ValueError("User message cannot be empty")
    
    if len(user_message) > 10000:
        print(f"⚠️ Very long user message: {len(user_message)} chars")
        user_message = user_message[:10000]  # Truncate to prevent token overflow
    
    # Build conversation history text
    history_text = ""
    last_topic = ""
    if conversation_history:
        for msg in conversation_history[-10:]:  # Last 10 messages for context
            role = "User" if msg["role"] == "user" else "Assistant"
            history_text += f"{role}: {msg['content']}\n"
        
        # Extract last topic from the most recent assistant response
        last_assistant = next((msg["content"] for msg in reversed(conversation_history) if msg["role"] == "assistant"), "")
        if last_assistant:
            # Get first sentence/topic (up to 150 chars)
            last_topic = last_assistant[:150].split('.')[0].strip()
    
    # Build the prompt with RAG context and conversation history
    full_prompt = f"""
{system_prompt}

### CONVERSATION HISTORY:
{history_text if history_text else "This is the first message in the conversation."}

### KNOWLEDGE BASE:
{context if context else "No specific context available."}

### USER QUERY:
{user_message}

### INSTRUCTIONS - READ CAREFULLY:

**Response Guidelines:**
1. **Source Accuracy**: Base your response EXCLUSIVELY on the Knowledge Base provided above. Never use external knowledge or make assumptions.

2. **Query Type Handling**:
   a) **Direct Questions** ("what is X", "who is Y"): Provide a clear, concise answer from the Knowledge Base
   b) **Follow-up Questions** ("more", "tell me more", "continue", "elaborate"):
      - Context topic: {last_topic if last_topic else "N/A"}
      - Continue discussing the SAME topic from the previous response
      - Provide NEW details not already mentioned
      - DO NOT ask for clarification
   c) **Relationship Questions** ("connection between X and Y", "how are X and Y related"):
      - Search for mentions of BOTH entities in the Knowledge Base
      - Extract and explain their relationship explicitly
      - If both entities appear in the content, explain the connection clearly
   d) **Comparison Questions** ("difference between X and Y", "compare X and Y"):
      - Extract information about both entities
      - Highlight key differences or similarities
   e) **List Questions** ("what are the features", "list the benefits"):
      - Extract and present items in a clear, natural format
      - Avoid raw bullet points or markdown
   f) **How/Why Questions**: Provide explanations based on the Knowledge Base content

3. **Entity Recognition**:
   - Recognize variations in names (e.g., "gowtham nachu", "gowthamnachu", "Gowtham Nachu")
   - Match entities even with minor spelling differences
   - Consider context from previous conversation when identifying entities

4. **Response Quality**:
   - Length: 2-4 sentences for direct answers, more for complex questions or follow-ups
   - Tone: Professional, clear, and informative
   - Format: Clean natural text only - NO markdown, images, HTML, or URLs
   - Accuracy: If information exists in the Knowledge Base but you're unsure, extract it carefully

5. **Negative Responses**:
   - If the Knowledge Base truly lacks relevant information: "I don't have information about that in my knowledge base."
   - ONLY use this when absolutely no relevant content exists
   - DO NOT use this if the information is present but in different wording

6. **Content Filtering**:
   - Remove all image references: ![...](...), image URLs, profile icons
   - Remove markdown formatting and HTML tags
   - Present testimonials and quotes naturally without special formatting
   - Filter out off-topic content (e.g., if discussing PramaanID, ignore CodeChef content)

7. **Conversation Continuity**:
   - Maintain context from previous messages
   - Avoid repeating information already provided
   - Build on previous responses when relevant
   - Reference earlier discussion naturally when appropriate

**Your Response:**
"""

    # === LLM PROVIDER CASCADE ===
    providers_tried = []
    last_error = None
    
    # Try Cerebras first (primary, free, fast)
    if cerebras_client and not use_fallback:
        try:
            print("🤖 Trying Cerebras (primary provider)...")
            response = await generate_with_cerebras(full_prompt)
            elapsed = (datetime.now() - start_time).total_seconds()
            print(f"✅ Cerebras succeeded in {elapsed:.2f}s")
            return response
        except Exception as e:
            providers_tried.append("Cerebras")
            last_error = str(e)
            print(f"❌ Cerebras failed: {e}")
            if "rate limit" in str(e).lower():
                print("⚠️ Rate limit hit on Cerebras")
            elif "timeout" in str(e).lower():
                print("⏱️ Timeout on Cerebras")
    
    # Fallback to Gemini
    try:
        print("🤖 Trying Gemini (fallback 1)...")
        providers_tried.append("Gemini")
        response = await generate_with_gemini(full_prompt)
        elapsed = (datetime.now() - start_time).total_seconds()
        print(f"✅ Gemini succeeded in {elapsed:.2f}s")
        return response
    except Exception as e:
        last_error = str(e)
        print(f"❌ Gemini failed: {e}")
        
        # Final fallback to Groq
        if groq_client:
            try:
                print("🤖 Trying Groq (fallback 2 - final attempt)...")
                providers_tried.append("Groq")
                response = await generate_with_groq(full_prompt)
                elapsed = (datetime.now() - start_time).total_seconds()
                print(f"✅ Groq succeeded in {elapsed:.2f}s")
                return response
            except Exception as groq_error:
                last_error = str(groq_error)
                print(f"❌ Groq failed: {groq_error}")
                providers_tried.append("Groq")
                
                # All providers failed - provide detailed error
                error_summary = f"All LLM providers failed. Tried: {', '.join(providers_tried)}. Last error: {last_error}"
                print(f"🚨 CRITICAL: {error_summary}")
                raise Exception(error_summary)
        else:
            error_summary = f"Primary providers failed. Tried: {', '.join(providers_tried)}. Groq not configured. Last error: {last_error}"
            print(f"🚨 CRITICAL: {error_summary}")
            raise Exception(error_summary)


async def generate_with_cerebras(prompt: str) -> str:
    """Generate response using Cerebras (fastest free option)."""
    if not cerebras_client:
        raise ValueError("Cerebras client not configured")
    
    try:
        response = cerebras_client.chat.completions.create(
            model="llama-3.3-70b",
            messages=[
                {"role": "user", "content": prompt}
            ],
            max_completion_tokens=2048,
            temperature=0.7,
            top_p=1,
            stream=False
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"Error with Cerebras: {e}")
        raise


async def generate_with_gemini(prompt: str) -> str:
    """Generate response using Gemini Flash."""
    try:
        # Use gemini-2.5-flash (latest stable version, free tier)
        model = genai.GenerativeModel('gemini-2.5-flash')
        response = model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                max_output_tokens=2048,
                temperature=0.7,
            ),
            safety_settings=[
                {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
            ]
        )
        return response.text
        
    except Exception as e:
        print(f"Error with Gemini: {e}")
        raise


async def generate_with_groq(prompt: str) -> str:
    """Generate response using Groq LLaMA3."""
    if not groq_client:
        raise ValueError("Groq client not configured")
    
    try:
        chat_completion = groq_client.chat.completions.create(
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            model="llama-3.3-70b-versatile",  # Updated to current supported model
            temperature=0.7,
            max_tokens=2048,
        )
        
        return chat_completion.choices[0].message.content
    except Exception as e:
        print(f"Error with Groq: {e}")
        raise


async def summarize_text(text: str, max_length: int = 500) -> str:
    """Summarize text using the LLM."""
    prompt = f"""
Summarize the following text in {max_length} words or less:

{text}

Summary:
"""
    
    return await generate_with_gemini(prompt)

"""Simple pattern-based responses to save API tokens."""

import re
from typing import Optional


# Common patterns and their responses
SIMPLE_PATTERNS = {
    # Greetings
    r'^(hello|hi|hey|hii|hiii|yo|sup|heya|hola)$': [
        "Hello! How can I help you today?",
        "Hi there! What can I do for you?",
        "Hey! How can I assist you?"
    ],
    
    r'\b(good morning|morning)\b': [
        "Good morning! How can I help you today?"
    ],
    
    r'\b(good afternoon|afternoon)\b': [
        "Good afternoon! How can I assist you?"
    ],
    
    r'\b(good evening|evening)\b': [
        "Good evening! What can I help you with?"
    ],
    
    r'\b(good night|goodnight|night)\b': [
        "Good night! Feel free to come back anytime you need help!"
    ],
    
    # Thanks
    r'\b(thank you|thanks|thank|thx|ty|tysm|appreciate)\b': [
        "You're welcome!",
        "Happy to help!",
        "Glad I could assist!"
    ],
    
    # Bye/Farewell
    r'\b(bye|goodbye|see you|cya|later|gotta go|take care)\b': [
        "Goodbye! Have a great day!",
        "See you later!",
        "Take care!"
    ],
    
    # Help/Assistance
    r'^(help|help me|assist|support|can you help)': [
        "I'm here to help! What would you like to know?",
        "Sure, I can assist you. What do you need help with?"
    ],
    
    # How are you
    r'\b(how are you|how r u|how ru|how are u doing|hows it going|whats up)\b': [
        "I'm doing great! How can I help you today?",
        "I'm here and ready to assist! What do you need?"
    ],
    
    # What's your name / Identity
    r'\b(what.*your name|who are you|what are you|whats your name)\b': [
        "I'm a helpful AI assistant. How can I help you?",
        "I'm an AI chatbot here to assist you!"
    ],
    
    # Yes/No simple confirmations
    r'^(yes|yeah|yep|yup|sure|ok|okay|alright|fine)$': [
        "Great! What would you like to know?",
        "Perfect! How can I assist you?"
    ],
    
    r'^(no|nope|nah|not really)$': [
        "Okay, no problem! Let me know if you need anything else.",
        "Alright! Is there anything else I can help with?"
    ],
    
    # Simple acknowledgments
    r'^(cool|nice|awesome|great|perfect|excellent|amazing)$': [
        "Glad to hear that! Anything else I can help with?",
        "Great! Let me know if you need anything else."
    ],
    
    # Apologies
    r'^(sorry|my bad|oops|excuse me)$': [
        "No worries! How can I help you?",
        "That's okay! What can I do for you?"
    ],
    
    # Greet me / Say hi variations
    r'\b(greet me|say hi|say hello|greet)\b': [
        "Hello! Nice to meet you! How can I assist you today?",
        "Hi there! Great to connect with you! What can I help with?"
    ],
    
    # Testing
    r'^(test|testing|hello world|test test)$': [
        "I'm working perfectly! How can I help you?",
        "Test successful! Ready to assist you!"
    ],
    
    # Can you / Are you able
    r'^(can you|are you able|do you)': [
        "Yes, I can help! What do you need?",
        "I'm here to assist! What would you like?"
    ],
    
    # Appreciation
    r'\b(love it|love this|this is great|you.*great|you.*awesome)\b': [
        "Thank you so much! Happy to help!",
        "I appreciate that! Let me know if you need anything else."
    ],
}


def get_simple_response(message: str) -> Optional[str]:
    """
    Check if the message matches simple patterns and return a response.
    
    Args:
        message: User's message
        
    Returns:
        Simple response if pattern matches, None otherwise
    """
    message_lower = message.lower().strip()
    
    # Empty or very short messages
    if not message_lower or len(message_lower) < 2:
        return "I'm here to help! Please ask me a question."
    
    # Check against patterns
    for pattern, responses in SIMPLE_PATTERNS.items():
        if re.search(pattern, message_lower, re.IGNORECASE):
            # Return first response (can randomize if needed)
            return responses[0]
    
    # No simple pattern matched
    return None


def is_simple_query(message: str) -> bool:
    """Check if message is a simple query that doesn't need LLM."""
    response = get_simple_response(message)
    return response is not None

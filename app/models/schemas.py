from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime


# Flow Data Models
class NodeData(BaseModel):
    """Base node data structure."""
    label: str
    
class MessageNodeData(NodeData):
    """Message node data."""
    message: str = ""

class ChatInputNodeData(NodeData):
    """Chat input node data."""
    variableName: str = "user_message"

class AIResponseNodeData(NodeData):
    """AI Response node data."""
    inputVariable: str = "user_question"
    useKnowledgeBase: bool = True
    prompt: Optional[str] = None

class ConditionNodeData(NodeData):
    """Condition node data."""
    variable: str = ""
    condition: str = ""

class FlowNode(BaseModel):
    """Flow node structure."""
    id: str
    type: Literal["start", "message", "chatInput", "aiResponse", "condition"]
    position: Dict[str, float]
    data: Dict[str, Any]  # Can be any of the above NodeData types
    
class FlowEdge(BaseModel):
    """Flow edge structure."""
    id: str
    source: str
    target: str
    animated: Optional[bool] = False
    type: Optional[str] = None
    style: Optional[Dict[str, Any]] = None

class FlowData(BaseModel):
    """Flow data structure."""
    nodes: List[FlowNode]
    edges: List[FlowEdge]
    
    @field_validator('nodes')
    def validate_start_node(cls, nodes):
        """Ensure there's at least one start node."""
        if not nodes:
            raise ValueError("Flow must have at least one node")
        start_nodes = [n for n in nodes if n.type == "start"]
        if not start_nodes:
            raise ValueError("Flow must have a start node")
        return nodes


class BotAppearance(BaseModel):
    """Bot widget appearance customization."""
    # Colors
    primary_color: str = "#00E5FF"  # Main accent color (buttons, highlights)
    secondary_color: str = "#00B8CC"  # Secondary accent color
    header_color: str = "#0a0f1a"  # Header background
    background_color: str = "#030617"  # Chat window background
    user_bubble_color: str = "#00E5FF"  # User message bubble
    bot_bubble_color: str = "#0a0f1a"  # Bot message bubble
    user_text_color: str = "#030617"  # User message text
    bot_text_color: str = "#ffffff"  # Bot message text
    
    # Avatar
    avatar_type: str = "default"  # "default", "image", "initials"
    avatar_url: Optional[str] = None  # URL to custom avatar image
    avatar_initials: Optional[str] = None  # For initials type (max 2 chars)
    
    # Widget Icon
    widget_icon_url: Optional[str] = None  # Custom icon for floating button
    
    # Custom Loading Animation
    loading_animation_url: Optional[str] = None  # GIF/video URL for loading
    
    # Chat Title & Subtitle
    chat_title: str = "Chat Assistant"
    chat_subtitle: Optional[str] = None
    
    # Loading Animation
    loading_style: str = "skeleton"  # "dots", "skeleton", "spinner", "pulse", "custom"
    
    # Button Style
    button_style: str = "round"  # "round", "square", "pill"
    position: str = "bottom-right"  # "bottom-right", "bottom-left"


class BotCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    system_prompt: str = Field(default="You are a helpful assistant.")
    flow_data: Optional[FlowData] = None
    appearance: Optional[BotAppearance] = None


class BotUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    system_prompt: Optional[str] = None
    is_active: Optional[bool] = None
    flow_data: Optional[FlowData] = None
    appearance: Optional[BotAppearance] = None


class BotResponse(BaseModel):
    id: str
    user_id: str
    name: str
    description: Optional[str]
    system_prompt: str
    api_key: str
    is_active: bool
    appearance: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime


class DocumentResponse(BaseModel):
    id: str
    bot_id: str
    filename: str
    file_type: str
    file_size: int
    chunk_count: int
    created_at: datetime


class ChatRequest(BaseModel):
    message: str = Field(..., max_length=4000)  # Removed min_length to allow empty messages for welcome flow
    session_id: str = Field(..., min_length=1, max_length=100)


class ChatResponse(BaseModel):
    response: str
    session_id: str
    sources: List[str] = []


class TrainResponse(BaseModel):
    success: bool
    message: str
    chunks_processed: int


class UploadResponse(BaseModel):
    success: bool
    filename: str
    file_size: int
    chunks: int
    # Optional detailed chunk info
    chunk_details: Optional[Dict[str, Any]] = None

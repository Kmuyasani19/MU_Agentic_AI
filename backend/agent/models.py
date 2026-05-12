from typing import TypedDict, List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum

class NavigationAction(str, Enum):
    NAVIGATE = "navigate"
    CLICK = "click"
    TYPE = "type"
    WAIT = "wait"
    READ = "read"
    EXTRACT = "extract"

class NavigationStep(BaseModel):
    action: NavigationAction
    target: str
    value: Optional[str] = None
    wait_for: Optional[str] = None
    description: str = ""

class NavigationPlan(BaseModel):
    steps: List[NavigationStep] = Field(default_factory=list)
    data_to_collect: List[Dict[str, str]] = Field(default_factory=list)

class ExtractedData(BaseModel):
    source_page: str
    page_type: str
    data_type: str
    content: Dict[str, Any]
    timestamp: datetime = Field(default_factory=datetime.now)

class UserSession(BaseModel):
    session_id: str
    authenticated: bool = False
    current_url: str = ""
    cookies: Optional[List[Dict]] = None
    navigation_history: List[str] = Field(default_factory=list)

class UserRequest(BaseModel):
    query: str
    session_id: str
    page_url: str = ""

class PublicDataSource(str, Enum):
    PROGRAMS = "programs"
    FEES = "fees"
    PAYMENT_METHODS = "payment_methods"
    REGULATIONS = "regulations"
    GUIDELINES = "guidelines"
    SCHOOLS = "schools"
    CONTACTS = "contacts"
    ADMISSIONS = "admissions"
    CALENDAR = "calendar"
    SCHOLARSHIPS = "scholarships"

class QueryIntent(BaseModel):
    requires_auth: bool
    public_data_type: Optional[PublicDataSource] = None
    confidence: float
    search_terms: List[str] = Field(default_factory=list)

class PublicDataResponse(BaseModel):
    source_url: str
    content: Dict[str, Any]
    extracted_at: datetime = Field(default_factory=datetime.now)

class PendingQuery(BaseModel):
    """Store a query that's waiting for login"""
    original_query: str
    intent: str
    timestamp: datetime = Field(default_factory=datetime.now)
    retry_count: int = 0

class ConversationMemory(BaseModel):
    """Store conversation history and pending queries"""
    session_id: str
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    pending_query: Optional[PendingQuery] = None
    logged_in: bool = False
    last_active: datetime = Field(default_factory=datetime.now)

class AgentState(TypedDict):
    user_request: UserRequest
    session: UserSession
    navigation_plan: Optional[NavigationPlan]
    extracted_data: List[ExtractedData]
    final_response: str
    errors: List[str]
    intent_data: Dict[str, Any]
    requires_auth: bool
    knowledge_base_hit: bool
    conversation_memory: Optional[ConversationMemory]  
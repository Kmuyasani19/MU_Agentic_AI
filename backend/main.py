from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Dict, Any
import uuid
from dotenv import load_dotenv
import os

load_dotenv()

from agent.models import UserSession, UserRequest, AgentState
from agent.graph import get_agent
from websocket_manager import manager  # Import from websocket_manager

app = FastAPI(title="Mulungushi University AI Agent")

# Enable CORS for Chrome extension
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Session storage
sessions: Dict[str, UserSession] = {}

class ChatRequest(BaseModel):
    query: str
    session_id: Optional[str] = None
    current_url: str = ""

class ChatResponse(BaseModel):
    session_id: str
    response: str
    error: Optional[str] = None

@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    await manager.connect(websocket, session_id)
    try:
        while True:
            # Keep connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, session_id)

@app.post("/api/chat")
async def chat(request: ChatRequest):
    """Main endpoint for user queries"""
    print(f"\n📨 Received: {request.query}")
    greeting_responses = {
        "hello": "Hello! I can help with Mulungushi University fees, programs, admissions, and academic info.",
        "hi": "Hi! Ask me about fees, programs, or university information.",
        "what are you capable of": "I can answer questions about Mulungushi University fees, programs, admissions, academic calendar, and regulations.",
        "who are you": "I'm the Mulungushi University AI Assistant, here to help with university information."
    }
    
    query_lower = request.query.lower().strip()
    for key, response in greeting_responses.items():
        if query_lower == key or query_lower.startswith(key):
            return ChatResponse(
                session_id=request.session_id or str(uuid.uuid4()),
                response=response,
                error=None
            )
    
    session_id = request.session_id
    if not session_id or session_id not in sessions:
        session_id = str(uuid.uuid4())
        sessions[session_id] = UserSession(
            session_id=session_id,
            current_url=request.current_url or ""
        )
        print(f"🆕 New session: {session_id}")
    else:
        print(f"🔄 Existing session: {session_id}")
    
    session = sessions[session_id]
    
    # Send status via WebSocket
    await manager.send_status(session_id, "📝 Processing your request...", "info")
    
    if request.current_url:
        session.current_url = request.current_url
    
    user_request = UserRequest(
        query=request.query,
        session_id=session_id,
        page_url=request.current_url or ""
    )
    
    initial_state: AgentState = {
        "user_request": user_request,
        "session": session,
        "navigation_plan": None,
        "extracted_data": [],
        "final_response": "",
        "errors": [],
        "intent_data": {},
        "requires_auth": False,
        "knowledge_base_hit": False
    }
    
    try:
        agent = get_agent()
        final_state = await agent.ainvoke(initial_state)
        
        sessions[session_id] = final_state["session"]
        
        await manager.send_status(session_id, "✅ Response ready", "success")
        
        errors = final_state.get("errors", [])
        error_msg = errors[0] if errors else None
        
        return ChatResponse(
            session_id=session_id,
            response=final_state.get("final_response", "I couldn't process your request."),
            error=error_msg
        )
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        await manager.send_status(session_id, f"❌ Error: {str(e)[:100]}", "error")
        return ChatResponse(
            session_id=session_id,
            response="Sorry, an error occurred while processing your request.",
            error=str(e)
        )

@app.get("/api/health")
async def health():
    return {"status": "healthy", "sessions": len(sessions)}

if __name__ == "__main__":
    import uvicorn
    print("🚀 Starting Mulungushi University AI Agent Server... DEVELOPED BY KAYASA MUYASANI")
    print("📍 Server running at http://localhost:8000")
    print("📡 API endpoint: http://localhost:8000/api/chat")
    print("🔌 WebSocket endpoint: ws://localhost:8000/ws/{session_id}")
    uvicorn.run(app, host="0.0.0.0", port=8000)
"""Conversation memory manager for user sessions - PERSISTENT STORAGE"""
import json
import os
from typing import Dict, Optional, List, Any
from datetime import datetime
from pathlib import Path
from agent.models import ConversationMemory, PendingQuery

# File-based storage for persistence across restarts
MEMORY_FILE = Path("./memory_storage.json")

class MemoryManager:
    """Manages conversation memory with file persistence"""
    
    def __init__(self):
        self._memory_store: Dict[str, ConversationMemory] = {}
        self._load_from_file()
    
    def _load_from_file(self):
        """Load memories from file"""
        if MEMORY_FILE.exists():
            try:
                with open(MEMORY_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for session_id, session_data in data.items():
                        memory = ConversationMemory(
                            session_id=session_id,
                            messages=session_data.get('messages', []),
                            logged_in=session_data.get('logged_in', False),
                            last_active=datetime.fromisoformat(session_data.get('last_active', datetime.now().isoformat()))
                        )
                        # Load pending query if exists
                        if session_data.get('pending_query'):
                            memory.pending_query = PendingQuery(**session_data['pending_query'])
                        self._memory_store[session_id] = memory
                print(f"📁 Loaded {len(self._memory_store)} conversation histories")
            except Exception as e:
                print(f"Error loading memory file: {e}")
    
    def _save_to_file(self):
        """Save memories to file"""
        try:
            data = {}
            for session_id, memory in self._memory_store.items():
                data[session_id] = {
                    "session_id": memory.session_id,
                    "messages": memory.messages,
                    "logged_in": memory.logged_in,
                    "last_active": memory.last_active.isoformat(),
                    "pending_query": memory.pending_query.model_dump() if memory.pending_query else None
                }
            with open(MEMORY_FILE, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Error saving memory file: {e}")
    
    def get_memory(self, session_id: str) -> ConversationMemory:
        """Get or create memory for a session"""
        if session_id not in self._memory_store:
            self._memory_store[session_id] = ConversationMemory(
                session_id=session_id,
                messages=[],
                pending_query=None,
                logged_in=False,
                last_active=datetime.now()
            )
            self._save_to_file()
        return self._memory_store[session_id]
    
    def update_memory(self, session_id: str, **kwargs):
        """Update memory fields"""
        memory = self.get_memory(session_id)
        for key, value in kwargs.items():
            if hasattr(memory, key):
                setattr(memory, key, value)
        memory.last_active = datetime.now()
        self._save_to_file()
    
    def set_pending_query(self, session_id: str, query: str, intent: str):
        """Store a query that's waiting for login"""
        memory = self.get_memory(session_id)
        memory.pending_query = PendingQuery(
            original_query=query,
            intent=intent
        )
        self._save_to_file()
    
    def get_pending_query(self, session_id: str) -> Optional[PendingQuery]:
        """Get pending query if any"""
        memory = self.get_memory(session_id)
        return memory.pending_query
    
    def clear_pending_query(self, session_id: str):
        """Clear pending query after execution"""
        memory = self.get_memory(session_id)
        memory.pending_query = None
        self._save_to_file()
    
    def set_logged_in(self, session_id: str, logged_in: bool = True):
        """Update login status"""
        self.update_memory(session_id, logged_in=logged_in)
    
    def add_message(self, session_id: str, role: str, content: str):
        """Add a message to conversation history"""
        memory = self.get_memory(session_id)
        memory.messages.append({
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat()
        })
        # Keep only last 50 messages
        if len(memory.messages) > 50:
            memory.messages = memory.messages[-50:]
        self._save_to_file()
    
    def get_first_user_message(self, session_id: str) -> Optional[str]:
        """Get the first user message in conversation history"""
        memory = self.get_memory(session_id)
        for msg in memory.messages:
            if msg.get('role') == 'user':
                return msg.get('content')
        return None
    
    def get_recent_context(self, session_id: str, limit: int = 5) -> str:
        """Get recent conversation context for LLM"""
        memory = self.get_memory(session_id)
        recent = memory.messages[-limit:] if memory.messages else []
        context = ""
        for msg in recent:
            role = "User" if msg['role'] == 'user' else "Assistant"
            context += f"{role}: {msg['content']}\n"
        return context

# Global instance
memory_manager = MemoryManager()
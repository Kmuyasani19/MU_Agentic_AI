import json
import re
from typing import Dict, List, Optional
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
import os
from dotenv import load_dotenv

from agent.models import PublicDataSource, QueryIntent
from agent.prompts import INTENT_CLASSIFIER_PROMPT

load_dotenv()

def get_llm():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not found")
    return ChatOpenAI(model="gpt-4o-mini", temperature=0, api_key=api_key)

async def classify_intent(query: str) -> QueryIntent:
    """Classify whether query requires login or can use public data"""
    print(f"🔍 Classifying intent: {query}")
    
    llm = get_llm()
    prompt = INTENT_CLASSIFIER_PROMPT.format(query=query)
    
    response = await llm.ainvoke([
        SystemMessage(content="You are a query classifier. Return ONLY valid JSON."),
        HumanMessage(content=prompt)
    ])
    
    try:
        content = response.content
        json_match = re.search(r'\{[\s\S]*\}', content)
        if json_match:
            intent_data = json.loads(json_match.group())
            
            # Convert string to enum if present
            public_data_type = intent_data.get('public_data_type')
            if public_data_type and public_data_type != 'null':
                try:
                    public_data_type = PublicDataSource(public_data_type)
                except ValueError:
                    public_data_type = None
            else:
                public_data_type = None
            
            return QueryIntent(
                requires_auth=intent_data.get('requires_auth', False),
                public_data_type=public_data_type,
                confidence=intent_data.get('confidence', 0.5),
                search_terms=intent_data.get('search_terms', [])
            )
    except Exception as e:
        print(f"Error classifying intent: {e}")
    
    # Default to public if uncertain
    return QueryIntent(
        requires_auth=False, 
        public_data_type=None, 
        confidence=0.5, 
        search_terms=[]
    )

async def search_knowledge_base(query: str, category: Optional[str] = None) -> List[Dict]:
    """Search the curated knowledge base"""
    from knowledge.vector_store import get_knowledge_base
    
    kb = get_knowledge_base()
    results = kb.search(query, k=3, category=category)
    return results
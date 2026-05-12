import json
import re
from typing import Dict, Any
from langgraph.graph import StateGraph, START, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
import os
from dotenv import load_dotenv

from openai import AsyncOpenAI
from agent.models import AgentState
from browser.controller import get_browser_controller
from browser.portal_navigator import PortalNavigator
from websocket_manager import manager
from memory_manager import memory_manager

load_dotenv()

def get_llm():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not found in .env file")
    return ChatOpenAI(model="gpt-4o", temperature=0, api_key=api_key)

# Login confirmation keywords
LOGIN_CONFIRMATION_KEYWORDS = [
    "logged in", "signed in", "i'm logged in", "i am logged in",
    "entered the portal", "login successful", "i've logged in",
    "i have logged in", "just logged in", "now logged in",
    "portal is open", "i'm in", "im in", "access granted"
]

# Navigation keywords - ONLY for explicit navigation commands
NAVIGATION_KEYWORDS = ["take me to", "go to", "navigate to", "open page"]

# Portal pages for navigation
PORTAL_PAGES = {
    "grades": "Grades",
    "balance": "Payments",
    "payments": "Payments",
    "courses": "Course registration",
    "timetable": "Timetable",
    "accommodation": "Apply for Accommodation"
}

# Student data keywords - these require portal access
STUDENT_DATA_KEYWORDS = [
    "my balance", "my grades", "my results", "my ca",
    "my courses", "my timetable", "my schedule",
    "my registration", "my student number", "my profile"
]

# Conversation memory keywords - handle without portal
MEMORY_KEYWORDS = [
    "what was my first", "what did i ask", "previous question",
    "earlier i asked", "remember when", "first request",
    "what did i say", "conversation history", "what did i just ask",
    "what was my first message"
]

# Public info keywords - use knowledge base
PUBLIC_KEYWORDS = [
    "what is", "what are", "tell me about", "explain", "define",
    "programs offered", "admission", "requirements", "calendar",
    "fees for", "school of", "faculty of", "campus", "contact",
    "application", "when is", "exam date", "ict", "course code",
    "mulungushi university", "mu.ac.zm", "website"
]

async def process_query(state: AgentState) -> Dict[str, Any]:
    """Main processing function with proper classification"""
    query = state['user_request'].query.lower()
    session_id = state['session'].session_id
    
    memory = memory_manager.get_memory(session_id)
    memory_manager.add_message(session_id, "user", query)
    
    print(f"📝 Processing: {query}")
    
    # STEP 1: Check if this is a login confirmation
    if any(keyword in query for keyword in LOGIN_CONFIRMATION_KEYWORDS):
        print("   🔐 Login confirmation detected!")
        
        browser = get_browser_controller()
        page = await browser._get_page(session_id)
        navigator = PortalNavigator(page)
        
        is_logged_in = await navigator.check_logged_in()
        
        if is_logged_in:
            memory_manager.set_logged_in(session_id, True)
            await manager.send_status(session_id, "✅ Login confirmed!", "success")
            
            pending = memory_manager.get_pending_query(session_id)
            if pending:
                print(f"   📋 Found pending query: {pending.original_query}")
                await manager.send_status(session_id, f"🔄 Executing: {pending.original_query}", "info")
                
                result = await execute_student_query(pending.original_query, session_id, navigator)
                memory_manager.clear_pending_query(session_id)
                memory_manager.add_message(session_id, "assistant", result)
                
                return {"final_response": f"✅ You're now logged in!\n\n{result}"}
            else:
                return {"final_response": "✅ You're now logged in! What would you like me to help you with?"}
        else:
            return {"final_response": "I don't see that you're logged in. Please complete the login on the page."}
    
    # STEP 2: Check for conversation memory questions (NO portal needed)
    if any(keyword in query for keyword in MEMORY_KEYWORDS):
        print("   💭 Memory query - checking conversation history")
        
        # Get first user message from memory
        first_message = memory_manager.get_first_user_message(session_id)
        
        if first_message:
            response = f"Your first message was: \"{first_message}\""
        else:
            response = "I don't have any previous conversation history in this session. Please ask me something first!"
        
        memory_manager.add_message(session_id, "assistant", response)
        return {"final_response": response}
    
    # STEP 3: Check if this is a public/information query
    is_public_query = any(keyword in query for keyword in PUBLIC_KEYWORDS)
    not_student = any(word in query for word in ["university", "mu.ac.zm", "website", "mulungushi"])
    
    if is_public_query or not_student:
        print("   📚 Public query - searching knowledge base")
        
        # Get recent conversation context
        conversation_context = memory_manager.get_recent_context(session_id, limit=3)
        
        from knowledge.vector_store import get_knowledge_base
        kb = get_knowledge_base()
        results = kb.search(query, k=3)
        
        if results:
            filtered = [r for r in results if 'analytics' not in r.get('title', '').lower()]
            if filtered:
                llm = get_llm()
                data_str = json.dumps([{"title": r['title'], "content": r['content'][:800]} for r in filtered[:2]], indent=2)
                
                prompt = f"""Previous conversation:
{conversation_context}

Current question: {query}

Information from knowledge base:
{data_str}

Answer based on the conversation history and the information above. Be helpful and concise."""

                response = await llm.ainvoke([HumanMessage(content=prompt)])
                memory_manager.add_message(session_id, "assistant", response.content)
                return {"final_response": response.content}
        
        memory_manager.add_message(session_id, "assistant", "I couldn't find that information. Please check the university website.")
        return {"final_response": "I couldn't find that information. Please check the university website."}
    
    # STEP 4: Navigation commands (explicit "take me to...")
    if any(keyword in query for keyword in NAVIGATION_KEYWORDS):
        for page_name in PORTAL_PAGES.keys():
            if page_name in query:
                print(f"   🧭 Navigation to {page_name}")
                browser = get_browser_controller()
                page = await browser._get_page(session_id)
                navigator = PortalNavigator(page)
                
                success, message = await navigator.navigate_to(page_name)
                response = f"I've taken you to the {PORTAL_PAGES[page_name]} page." if success else f"Could not find {page_name} page."
                memory_manager.add_message(session_id, "assistant", response)
                return {"final_response": response}
    
    # STEP 5: Student-specific data queries (require portal login)
    if any(keyword in query for keyword in STUDENT_DATA_KEYWORDS):
        print("   👨‍🎓 Student data query - checking portal")
        
        browser = get_browser_controller()
        page = await browser._get_page(session_id)
        navigator = PortalNavigator(page)
        
        # Check if portal is accessible
        try:
            await page.goto("https://edurole.mu.ac.zm", timeout=10000, wait_until="domcontentloaded")
        except Exception as e:
            error_msg = f"Cannot reach the student portal. Error: {str(e)[:100]}"
            memory_manager.add_message(session_id, "assistant", error_msg)
            return {"final_response": error_msg}
        
        is_logged_in = await navigator.check_logged_in()
        
        if not is_logged_in:
            # Store pending query
            memory_manager.set_pending_query(session_id, state['user_request'].query, "student_query")
            await manager.send_status(session_id, "🔐 Opening login page...", "info")
            
            await page.goto("https://edurole.mu.ac.zm/login", wait_until="domcontentloaded")
            
            response = f"""🔐 **Login Required**

To access your personal student information, you need to log into the portal first.

**I've opened the login page for you.** Please log in with your credentials, then reply with "logged in".

Once you confirm, I'll automatically answer: **{state['user_request'].query}**

Waiting for your login confirmation..."""
            
            memory_manager.add_message(session_id, "assistant", response)
            return {"final_response": response}
        
        # User is logged in, execute the query
        result = await execute_student_query(state['user_request'].query, session_id, navigator)
        memory_manager.add_message(session_id, "assistant", result)
        return {"final_response": result}
    
    # STEP 6: Fallback - nothing matched
    response = "I'm not sure how to help with that. Try asking about:\n- Programs offered\n- Fees and payments\n- Your grades or balance (requires login)\n- Exam dates"
    memory_manager.add_message(session_id, "assistant", response)
    return {"final_response": response}

async def execute_student_query(query: str, session_id: str, navigator: PortalNavigator) -> str:
    """Execute a student-specific query after login confirmation"""
    
    query_lower = query.lower()
    
    # Balance/payment queries
    if "balance" in query_lower or "fee" in query_lower or "payment" in query_lower:
        print("   💰 Extracting balance...")
        balance_data = await navigator.extract_balance()
        
        if balance_data and balance_data.get('current_balance') is not None:
            return format_balance_response(balance_data)
        else:
            await navigator.navigate_to_balance()
            balance_data = await navigator.extract_balance()
            if balance_data and balance_data.get('current_balance') is not None:
                return format_balance_response(balance_data)
            return "I couldn't find your balance information. Please check the Payments page manually."
    
    # Grades queries
    elif "grade" in query_lower or "result" in query_lower or "ca" in query_lower:
        print("   📊 Extracting grades...")
        grades_data = await navigator.extract_grades()
        
        if grades_data and grades_data.get('years'):
            return format_grades_response(grades_data)
        else:
            await navigator.navigate_to_grades()
            grades_data = await navigator.extract_grades()
            if grades_data and grades_data.get('years'):
                return format_grades_response(grades_data)
            return "No grades found. Please check if grades have been published."
    
    # Courses queries
    elif "course" in query_lower or "registration" in query_lower:
        print("   📚 Extracting courses...")
        courses_data = await navigator.extract_courses()
        
        if courses_data and courses_data.get('semesters'):
            return format_courses_response(courses_data)
        else:
            await navigator.navigate_to_courses()
            courses_data = await navigator.extract_courses()
            if courses_data and courses_data.get('semesters'):
                return format_courses_response(courses_data)
            return "I couldn't find your course information."
    
    # Timetable queries
    elif "timetable" in query_lower or "schedule" in query_lower:
        print("   📅 Extracting timetable...")
        timetable_data = await navigator.extract_timetable()
        if timetable_data and timetable_data.get('entries'):
            return format_timetable_response(timetable_data)
        return "I couldn't find your timetable."
    
    # Profile queries
    elif "student info" in query_lower or "profile" in query_lower:
        print("   👤 Extracting student info...")
        info = await navigator.get_student_info()
        if info:
            return format_student_info_response(info)
        return "I couldn't find your student information."
    
    # Accommodation
    elif "accommodation" in query_lower:
        await navigator.navigate_to_accommodation()
        return "I've opened the Accommodation application page for you."
    
    return "I'm not sure what you're asking. Please try: 'check my balance', 'show my grades', or 'what courses am I taking?'"

def format_balance_response(data: dict) -> str:
    """Format balance response safely"""
    current_balance = data.get('current_balance')
    
    if current_balance is None:
        return "I couldn't retrieve your balance. Please check the Payments page."
    
    if current_balance < 0:
        return f"💰 You have a credit balance of **K{abs(current_balance):,.2f}**"
    elif current_balance > 0:
        return f"💰 Your outstanding balance is **K{current_balance:,.2f}**"
    else:
        return "💰 Your account is fully settled with **K0.00** balance."

def format_grades_response(data: dict) -> str:
    if not data or not data.get('years'):
        return "No grades found."
    
    response = f"📊 **{data.get('student_name', 'Student')}**\n\n"
    for year in data.get('years', []):
        response += f"**{year.get('year', 'N/A')}**\n"
        for course in year.get('courses', [])[:10]:
            grade = course.get('grade', 'N/A')
            emoji = "✅" if grade in ['A', 'B'] else "📝" if grade in ['C', 'D'] else "❌" if grade == 'F' else "📖"
            response += f"  {emoji} {course.get('code', 'N/A')}: **{grade}**\n"
        response += "\n"
    return response

def format_courses_response(data: dict) -> str:
    if not data or not data.get('semesters'):
        return "No course information found."
    
    response = f"🎓 **{data.get('program', 'N/A')}**\n\n"
    for semester in data.get('semesters', []):
        response += f"**{semester.get('name', 'N/A')}**\n"
        for course in semester.get('courses', []):
            response += f"  📖 {course.get('code', 'N/A')}: {course.get('name', 'N/A')}\n"
        response += "\n"
    return response

def format_timetable_response(data: dict) -> str:
    entries = data.get('entries', [])
    if not entries:
        return "No timetable entries found."
    response = "📅 **Your Schedule**\n"
    for entry in entries[:10]:
        response += f"  {entry.get('day', 'N/A')}: {entry.get('time', 'N/A')} - {entry.get('course', 'N/A')}\n"
    return response

def format_student_info_response(data: dict) -> str:
    return f"""👤 **Student Information**
• Name: {data.get('name', 'N/A')}
• Student Number: {data.get('student_number', 'N/A')}
• Program: {data.get('program', 'N/A')}
• School: {data.get('school', 'N/A')}"""

def create_agent():
    graph = StateGraph(AgentState)
    graph.add_node("process", process_query)
    graph.add_edge(START, "process")
    graph.add_edge("process", END)
    return graph.compile()

_agent = None

def get_agent():
    global _agent
    if _agent is None:
        _agent = create_agent()
    return _agent
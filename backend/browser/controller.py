from playwright.async_api import async_playwright, Browser, Page
from typing import Dict, Any, Optional, Tuple
import asyncio

from agent.models import NavigationStep, UserSession

class BrowserController:
    def __init__(self):
        self._browser: Optional[Browser] = None
        self._pages: Dict[str, Page] = {}
        # Multiple possible base URLs for Mulungushi University
        self.mu_urls = [
            "https://edurole.mu.ac.zm/",
            "https://mu.ac.zm/", 
            "https://moodle.mu.ac.zm/",
            "https://mu.ac.zm/academic-support-services/",
            "https://mu.ac.zm/career-services/",
            "https://mu.ac.zm/",
            "https://.mu.ac.zm/programmes/"
        ]
        self.current_base_url = self.mu_urls[0]
    
    async def _get_page(self, session_id: str) -> Page:
        """Get existing page or create new one for session"""
        if session_id in self._pages and not self._pages[session_id].is_closed():
            return self._pages[session_id]
        
        if not self._browser:
            playwright = await async_playwright().start()
            self._browser = await playwright.chromium.launch(headless=False)
        
        context = await self._browser.new_context()
        page = await context.new_page()
        self._pages[session_id] = page
        return page
    
    async def try_navigate(self, url: str, session_id: str) -> Tuple[bool, str]:
        """Try multiple URL variations if one fails"""
        page = await self._get_page(session_id)
        
        # If it's a full URL already, try directly
        if url.startswith('http'):
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                return True, url
            except Exception as e:
                return False, str(e)
        
        # Try different base URLs
        for base_url in self.mu_urls:
            full_url = base_url + url
            try:
                print(f"    Trying: {full_url}")
                await page.goto(url, wait_until="commit", timeout=30000)
                self.current_base_url = base_url
                return True, full_url
            except Exception as e:
                continue
        
        return False, "All URLs failed"
    
    async def execute_step(self, step: NavigationStep, session: UserSession) -> Dict[str, Any]:
        """Execute a single navigation step"""
        page = await self._get_page(session.session_id)
        
        try:
            if step.action.value == "navigate":
                success, result = await self.try_navigate(step.target, session.session_id)
                if success:
                    session.current_url = result
                    return {"success": True}
                else:
                    return {"error": f"Navigation failed: {result}"}
            
            elif step.action.value == "extract":
                from browser.dom_reader import DOMReader
                reader = DOMReader(page)
                if step.target == "grades":
                    data = await reader.extract_grades()
                elif step.target == "balance":
                    data = await reader.extract_balance()
                elif step.target == "login_status":
                    is_logged_in, msg = await reader.check_login_status()
                    data = {"is_logged_in": is_logged_in, "message": msg}
                else:
                    data = {"error": f"Unknown extraction type: {step.target}"}
                print(f"    Extracted: {list(data.keys()) if data else 'empty'}")
                return {"success": True, "extracted": True, "data": data}
            
            elif step.action.value == "wait":
                wait_time = int(step.target) if step.target and step.target.isdigit() else 2
                print(f"    Waiting {wait_time} seconds...")
                await asyncio.sleep(wait_time)
                return {"success": True}
            
            elif step.action.value == "click":
                print(f"    Clicking: {step.target}")
                await page.click(step.target, timeout=10000)
                await page.wait_for_load_state("networkidle")
                return {"success": True}
            
            elif step.action.value == "type":
                print(f"    Typing into: {step.target}")
                await page.fill(step.target, step.value or "")
                return {"success": True}
            
            else:
                return {"error": f"Unknown action: {step.action}"}
                
        except Exception as e:
            print(f"    Error: {str(e)}")
            return {"error": str(e)}
    
    async def get_current_url(self, session_id: str) -> str:
        page = await self._get_page(session_id)
        return page.url
    
    async def get_page_content(self, session_id: str) -> str:
        page = await self._get_page(session_id)
        return await page.content()
    
    async def close_session(self, session_id: str):
        if session_id in self._pages:
            await self._pages[session_id].close()
            del self._pages[session_id]

# Singleton instance
_browser_controller = None

def get_browser_controller():
    global _browser_controller
    if _browser_controller is None:
        _browser_controller = BrowserController()
    return _browser_controller
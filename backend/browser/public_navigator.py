from playwright.async_api import Page
from typing import Dict, Any, List
import json
import re
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
import os
from dotenv import load_dotenv

from agent.prompts import PUBLIC_NAVIGATION_PROMPT, PUBLIC_DATA_EXTRACTOR_PROMPT
from agent.models import PublicDataSource, NavigationPlan, NavigationStep

load_dotenv()

def get_llm():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not found")
    return ChatOpenAI(model="gpt-4o-mini", temperature=0, api_key=api_key)

class PublicNavigator:
    """Navigates public website (mu.ac.zm) without login requirements"""
    
    def __init__(self, page: Page):
        self.page = page
        self.base_url = "https://www.mu.ac.zm"
        self.llm = get_llm()
    
    async def plan_public_navigation(self, query: str, data_type: str) -> NavigationPlan:
        """Create navigation plan for public data extraction"""
        print(f"🗺️ Planning public navigation for: {data_type}")
        
        prompt = PUBLIC_NAVIGATION_PROMPT.format(query=query, data_type=data_type)
        
        response = await self.llm.ainvoke([
            SystemMessage(content="Return ONLY valid JSON."),
            HumanMessage(content=prompt)
        ])
        
        try:
            content = response.content
            json_match = re.search(r'\{[\s\S]*\}', content)
            if json_match:
                plan_dict = json.loads(json_match.group())
                steps = []
                for step_data in plan_dict.get('steps', []):
                    steps.append(NavigationStep(**step_data))
                return NavigationPlan(steps=steps, data_to_collect=plan_dict.get('data_to_collect', []))
        except Exception as e:
            print(f"Error planning navigation: {e}")
        
        return NavigationPlan(steps=[], data_to_collect=[])
    
    async def extract_public_data(self, data_type: str, query: str) -> Dict[str, Any]:
        """Extract public data from current page using LLM - handles dynamic content and documents"""
        print(f"📊 Extracting public data: {data_type}")
        
        # Method 1: Try to get rendered text content (handles JavaScript-loaded content)
        text_content = await self.page.evaluate('''
            () => {
                // Get all visible text content
                const visibleText = [];
                const walker = document.createTreeWalker(
                    document.body,
                    NodeFilter.SHOW_TEXT,
                    {
                        acceptNode: function(node) {
                            if (node.parentElement && 
                                window.getComputedStyle(node.parentElement).display !== 'none' &&
                                node.textContent.trim().length > 0) {
                                return NodeFilter.FILTER_ACCEPT;
                            }
                            return NodeFilter.FILTER_REJECT;
                        }
                    }
                );
                
                while (walker.nextNode()) {
                    const text = walker.currentNode.textContent.trim();
                    if (text.length > 0) {
                        visibleText.push(text);
                    }
                }
                
                return visibleText.join('\\n').substring(0, 30000);
            }
        ''')
        
        # If we have text content, use it
        if text_content and len(text_content) > 200:
            print(f"   Got {len(text_content)} characters of visible text")
            content_to_use = text_content
        else:
            # Fallback: try to get page HTML
            html_content = await self.page.content()
            if len(html_content) < 200:
                return {"error": "No content loaded", "suggestion": "Try a more specific query"}
            content_to_use = html_content[:15000]
            print(f"   No visible text, using HTML ({len(content_to_use)} chars)")
        
        # Method 2: Check for links to PDFs or documents
        document_links = await self.page.evaluate('''
            () => {
                const links = [];
                const elements = document.querySelectorAll('a[href$=".pdf"], a[href$=".doc"], a[href$=".docx"], a[href$=".txt"]');
                for (const el of elements) {
                    links.push({
                        text: el.innerText.trim(),
                        url: el.href
                    });
                }
                return links;
            }
        ''')
        
        if document_links:
            print(f"   Found {len(document_links)} document links")
            # Try to extract info from document links
            doc_info = []
            for link in document_links[:3]:  # Limit to first 3
                doc_info.append(f"- {link['text']}: {link['url']}")
            content_to_use += f"\n\nRelevant Documents Found:\n" + "\n".join(doc_info)
        
        # Method 3: Try to extract lists/tables
        structured_data = await self.page.evaluate('''
            () => {
                const result = { lists: [], tables: [] };
                
                // Extract ul/ol lists
                const lists = document.querySelectorAll('ul, ol');
                for (const list of lists) {
                    const items = [];
                    for (const item of list.querySelectorAll('li')) {
                        const text = item.innerText.trim();
                        if (text) items.push(text);
                    }
                    if (items.length > 0) result.lists.push(items);
                }
                
                // Extract tables
                const tables = document.querySelectorAll('table');
                for (const table of tables) {
                    const rows = [];
                    for (const row of table.querySelectorAll('tr')) {
                        const cells = [];
                        for (const cell of row.querySelectorAll('td, th')) {
                            cells.push(cell.innerText.trim());
                        }
                        if (cells.length > 0) rows.push(cells);
                    }
                    if (rows.length > 0) result.tables.push(rows);
                }
                
                return result;
            }
        ''')
        
        if structured_data.get('lists') or structured_data.get('tables'):
            print(f"   Found {len(structured_data.get('lists', []))} lists and {len(structured_data.get('tables', []))} tables")
            content_to_use += f"\n\nStructured Data Found:\n{json.dumps(structured_data, indent=2)}"
        
        # Use LLM to extract relevant information
        prompt = PUBLIC_DATA_EXTRACTOR_PROMPT.format(
            data_type=data_type,
            page_content=content_to_use[:25000],  # Limit size
            user_query=query
        )
        
        try:
            response = await self.llm.ainvoke([
                SystemMessage(content="Extract relevant information from the webpage content. Return ONLY valid JSON."),
                HumanMessage(content=prompt)
            ])
            
            content = response.content
            print(f"   LLM response length: {len(content)} characters")
            
            json_match = re.search(r'\{[\s\S]*\}', content)
            if json_match:
                extracted = json.loads(json_match.group())
                return extracted
            else:
                # If no JSON, return the raw response as text
                return {"response": content, "note": "Information extracted from website"}
                
        except Exception as e:
            print(f"Error extracting data: {e}")
            return {"error": str(e), "raw_content": content_to_use[:1000]}
    
    async def search_website(self, query: str) -> Dict[str, Any]:
        """Search the public website for information"""
        print(f"🔍 Searching website for: {query}")
        
        search_url = f"{self.base_url}/?s={query.replace(' ', '+')}"
        await self.page.goto(search_url, wait_until="domcontentloaded")
        
        # Wait for search results
        await self.page.wait_for_timeout(2000)
        
        results = await self.page.evaluate('''
            () => {
                const results = [];
                const items = document.querySelectorAll('.search-result, article, .post, .entry');
                for (const item of items.slice(0, 5)) {
                    const title = item.querySelector('h2, h3, .title, .entry-title')?.innerText || '';
                    const link = item.querySelector('a')?.href || '';
                    const excerpt = item.querySelector('.excerpt, .summary, p')?.innerText || '';
                    if (title) {
                        results.push({ title, link, excerpt: excerpt.substring(0, 300) });
                    }
                }
                return results;
            }
        ''')
        
        return {"search_results": results, "query": query}
    
    async def extract_from_sitemap(self) -> Dict[str, Any]:
        """Try to find sitemap and extract page structure"""
        try:
            # Try common sitemap locations
            sitemap_urls = [
                f"{self.base_url}/sitemap.xml",
                f"{self.base_url}/sitemap_index.xml",
                f"{self.base_url}/page-sitemap.xml"
            ]
            
            for sitemap_url in sitemap_urls:
                response = await self.page.goto(sitemap_url)
                if response and response.ok:
                    content = await self.page.content()
                    # Extract URLs from sitemap
                    urls = re.findall(r'<loc>(.*?)</loc>', content)
                    return {"sitemap_found": True, "urls": urls[:20]}
            
            return {"sitemap_found": False}
        except Exception as e:
            return {"sitemap_found": False, "error": str(e)}
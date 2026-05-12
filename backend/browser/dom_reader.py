from playwright.async_api import Page
from typing import Dict, Any, List, Tuple

class DOMReader:
    def __init__(self, page: Page):
        self.page = page

    async def extract_grades(self) -> Dict[str, Any]:
        """Extract grades from current page"""
        try:
            await self.page.wait_for_timeout(1000)
            
            result = await self.page.evaluate('''
                () => {
                    const result = { courses: [], semester: "", gpa: null };
                    
                    const semesterEl = document.querySelector('.semester-title, .academic-year, h2, h3');
                    if (semesterEl) result.semester = semesterEl.innerText.trim();
                    
                    const tables = document.querySelectorAll('table');
                    let gradeTable = null;
                    
                    for (const table of tables) {
                        const text = table.innerText;
                        if ((text.includes('Grade') || text.includes('Marks')) && 
                            (text.includes('Course') || text.includes('Subject'))) {
                            gradeTable = table;
                            break;
                        }
                    }
                    
                    if (gradeTable) {
                        const rows = gradeTable.querySelectorAll('tbody tr');
                        for (const row of rows) {
                            const cells = row.querySelectorAll('td');
                            if (cells.length >= 3) {
                                result.courses.push({
                                    code: cells[0]?.innerText.trim() || '',
                                    name: cells[1]?.innerText.trim() || '',
                                    credits: parseFloat(cells[2]?.innerText) || 0,
                                    grade: cells[3]?.innerText.trim() || ''
                                });
                            }
                        }
                    }
                    
                    const gpaEl = document.querySelector('.gpa, .cgpa, .grade-point-average');
                    if (gpaEl) {
                        const match = gpaEl.innerText.match(/\\d+\\.?\\d*/);
                        if (match) result.gpa = parseFloat(match[0]);
                    }
                    
                    return result;
                }
            ''')
            return result
        except Exception as e:
            print(f"Error extracting grades: {e}")
            return {"courses": [], "error": str(e)}

    async def extract_balance(self) -> Dict[str, Any]:
        """Extract fee balance from current page"""
        try:
            await self.page.wait_for_timeout(1000)
            
            result = await self.page.evaluate('''
                () => {
                    const result = {
                        current_balance: null,
                        due_date: null,
                        outstanding: null,
                        currency: "ZMW"
                    };
                    
                    const balanceSelectors = [
                        '.balance-amount', '.current-balance', '.amount-due',
                        '.fee-balance', '.outstanding-fees', '.total-due'
                    ];
                    
                    for (const selector of balanceSelectors) {
                        const el = document.querySelector(selector);
                        if (el) {
                            const text = el.innerText;
                            const match = text.match(/[\\d,]+\\.?\\d*/);
                            if (match) {
                                result.current_balance = parseFloat(match[0].replace(/,/g, ''));
                                break;
                            }
                        }
                    }
                    
                    const dateSelectors = ['.due-date', '.payment-deadline', '.deadline'];
                    for (const selector of dateSelectors) {
                        const el = document.querySelector(selector);
                        if (el) {
                            const text = el.innerText;
                            const dateMatch = text.match(/\\d{4}-\\d{2}-\\d{2}|\\d{2}\\/\\d{2}\\/\\d{4}/);
                            if (dateMatch) {
                                result.due_date = dateMatch[0];
                                break;
                            }
                        }
                    }
                    
                    return result;
                }
            ''')
            return result
        except Exception as e:
            print(f"Error extracting balance: {e}")
            return {"error": str(e)}

    async def check_login_status(self) -> Tuple[bool, str]:
        """Check if user is logged into the portal"""
        try:
            # Fixed: Removed invalid :contains() selector
            is_logged_in = await self.page.evaluate('''
                () => {
                    const logoutIndicators = [
                        '.logout-btn', '.user-menu', '.profile-icon'
                    ];
                    
                    // Check for logout button by text content
                    const allButtons = document.querySelectorAll('a, button');
                    for (const btn of allButtons) {
                        const text = btn.innerText.toLowerCase();
                        if (text.includes('logout') || text.includes('sign out')) {
                            return true;
                        }
                    }
                    
                    for (const sel of logoutIndicators) {
                        const el = document.querySelector(sel);
                        if (el && el.offsetParent !== null) return true;
                    }
                    
                    const url = window.location.href;
                    if (url.includes('/student/') || url.includes('/dashboard')) return true;
                    
                    const loginForm = document.querySelector('form[action*="login"], #loginForm');
                    if (loginForm) return false;
                    
                    return false;
                }
            ''')
            
            if is_logged_in:
                return True, ""
            return False, "Please log into the Mulungushi University portal"
            
        except Exception as e:
            print(f"Error checking login: {e}")
            return False, f"Authentication check failed: {e}"
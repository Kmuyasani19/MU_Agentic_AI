from playwright.async_api import Page
from typing import Dict, Any, Tuple, List
import re

class PortalNavigator:
    """Navigates the Mulungushi University Student Portal"""
    
    def __init__(self, page: Page):
        self.page = page
        self.base_url = "https://edurole.mu.ac.zm"
    
    async def check_logged_in(self) -> bool:
        """Check if user is logged into the portal"""
        try:
            is_logged_in = await self.page.evaluate('''
                () => {
                    const text = document.body.innerText;
                    
                    if (text.includes('Student Number:') ||
                        text.includes('Logout') ||
                        text.includes('BACK TO PROFILE') ||
                        text.includes('STATEMENT OF RESULTS') ||
                        text.includes('Course Evaluation') ||
                        (text.includes('Payments') && text.includes('Timetable'))) {
                        return true;
                    }
                    
                    const hasLoginForm = document.querySelector('input[type="password"]');
                    if (hasLoginForm) return false;
                    
                    return false;
                }
            ''')
            return is_logged_in
        except Exception as e:
            print(f"Error checking login: {e}")
            return False
    
    async def ensure_logged_in(self) -> bool:
        """Ensure user is logged in, navigate to login if not"""
        is_logged_in = await self.check_logged_in()
        
        if not is_logged_in:
            print("   🔐 Not logged in, navigating to login page")
            await self.page.goto(f"{self.base_url}/login", wait_until="domcontentloaded")
            return False
        
        return True
    
    async def navigate_to_balance(self) -> Tuple[bool, str]:
        """Navigate to balance page using direct URL"""
        try:
            if not await self.ensure_logged_in():
                return False, "Please log in first"
            
            # Use the direct URL for payments/personal
            await self.page.goto(f"{self.base_url}/payments/personal", wait_until="domcontentloaded")
            await self.page.wait_for_timeout(2000)  # Wait for page to load
            
            return True, "Navigated to Balance page"
            
        except Exception as e:
            return False, str(e)
    
    async def navigate_to_grades(self) -> Tuple[bool, str]:
        """Navigate to grades page - using your provided URL"""
        try:
            if not await self.ensure_logged_in():
                return False, "Please log in first"
            
            # Navigate to grades page
            # The grades page is likely accessible after login
            # Try common grades URL patterns
            grade_urls = [
                f"{self.base_url}/grades/grades",
                f"{self.base_url}/academic/grades/grades",
                f"{self.base_url}/student/grades/grades",
                f"{self.base_url}/results"
            ]
            
            for url in grade_urls:
                try:
                    await self.page.goto(url, wait_until="domcontentloaded")
                    # Check if we got a valid page (not login redirect)
                    if "login" not in self.page.url:
                        await self.page.wait_for_timeout(2000)
                        return True, "Navigated to Grades page"
                except:
                    continue
            
            # Fallback: try clicking the Grades menu item
            clicked = await self.page.evaluate('''
                () => {
                    const links = document.querySelectorAll('a, .nav-item, .menu-item');
                    for (const link of links) {
                        const text = link.innerText.toLowerCase();
                        if (text === 'grades' || text === 'view ca' || text.includes('grade')) {
                            link.click();
                            return true;
                        }
                    }
                    return false;
                }
            ''')
            
            if clicked:
                await self.page.wait_for_load_state("networkidle")
                return True, "Navigated to Grades page"
            
            return False, "Could not find Grades page"
            
        except Exception as e:
            return False, str(e)
    
    async def navigate_to_accommodation(self) -> Tuple[bool, str]:
        """Navigate to accommodation page"""
        try:
            if not await self.ensure_logged_in():
                return False, "Please log in first"
            
            clicked = await self.page.evaluate('''
                () => {
                    const links = document.querySelectorAll('a, .nav-item, .menu-item');
                    for (const link of links) {
                        const text = link.innerText.toLowerCase();
                        if (text.includes('accommodation') || text.includes('apply for accommodation')) {
                            link.click();
                            return true;
                        }
                    }
                    return false;
                }
            ''')
            
            if clicked:
                await self.page.wait_for_load_state("networkidle")
                return True, "Navigated to Accommodation page"
            return False, "Could not find Accommodation link"
        except Exception as e:
            return False, str(e)
    
    async def navigate_to_courses(self) -> Tuple[bool, str]:
        """Navigate to courses/personal info page using your provided URL"""
        try:
            if not await self.ensure_logged_in():
                return False, "Please log in first"
            
            # Use the direct URL for information/personal
            await self.page.goto(f"{self.base_url}/information/personal", wait_until="domcontentloaded")
            await self.page.wait_for_timeout(2000)
            
            return True, "Navigated to Personal Information page"
            
        except Exception as e:
            return False, str(e)
    
    async def navigate_to_payments(self) -> Tuple[bool, str]:
        """Alias for navigate_to_balance"""
        return await self.navigate_to_balance()
    
    async def extract_balance(self) -> Dict[str, Any]:
        """Extract balance from the payments page"""
        try:
            # Make sure we're on the payments page
            if 'payments' not in self.page.url:
                await self.navigate_to_balance()
            
            balance_data = await self.page.evaluate('''
                () => {
                    const result = {
                        current_balance: null,
                        opening_balance: null,
                        transactions: [],
                        total_billed: 0,
                        total_paid: 0
                    };
                    
                    const text = document.body.innerText;
                    
                    const balanceMatch = text.match(/OUTSTANDING BALANCE:\\s*[KZMW]*\\s*([\\d,]+)/i) ||
                                        text.match(/Current Balance:\\s*[KZMW]*\\s*([\\d,]+)/i) ||
                                        text.match(/Amount Due:\\s*[KZMW]*\\s*([\\d,]+)/i);
                    
                    if (balanceMatch) {
                        result.current_balance = parseFloat(balanceMatch[1].replace(/,/g, ''));
                    }
                    
                    const tables = document.querySelectorAll('table');
                    for (const table of tables) {
                        const rows = table.querySelectorAll('tr');
                        for (const row of rows) {
                            const cells = row.querySelectorAll('td');
                            if (cells.length >= 3) {
                                const rowText = row.innerText;
                                if (rowText.includes('BILLING') || rowText.includes('PAYMENT')) {
                                    result.transactions.push({
                                        date: cells[0]?.innerText.trim() || '',
                                        description: cells[1]?.innerText.trim() || '',
                                        amount: parseFloat(cells[2]?.innerText.replace(/[^\\d.-]/g, '')) || 0
                                    });
                                }
                            }
                        }
                    }
                    
                    return result;
                }
            ''')
            return balance_data
            
        except Exception as e:
            print(f"Error extracting balance: {e}")
            return {}
    
    async def extract_grades(self) -> Dict[str, Any]:
        """Extract grades from the grades page"""
        try:
            if 'grades' not in self.page.url:
                await self.navigate_to_grades()
            
            grades_data = await self.page.evaluate('''
                () => {
                    const result = {
                        student_name: '',
                        student_number: '',
                        program: '',
                        years: []
                    };
                    
                    const text = document.body.innerText;
                    
                    const nameMatch = text.match(/Student Name:\\s*([^\\n]+)/i) ||
                                     text.match(/Results for:\\s*([^\\n]+)/i);
                    if (nameMatch) result.student_name = nameMatch[1].trim();
                    
                    const numMatch = text.match(/Student Number:\\s*(\\d+)/i);
                    if (numMatch) result.student_number = numMatch[1];
                    
                    const progMatch = text.match(/Program:\\s*([^\\n]+)/i);
                    if (progMatch) result.program = progMatch[1].trim();
                    
                    const tables = document.querySelectorAll('table');
                    for (const table of tables) {
                        if (table.innerText.includes('Course') && table.innerText.includes('Grade')) {
                            const rows = table.querySelectorAll('tr');
                            let currentYear = '';
                            
                            for (const row of rows) {
                                const cells = row.querySelectorAll('td');
                                if (cells.length >= 3) {
                                    const firstCell = cells[0].innerText.trim();
                                    
                                    if (firstCell.match(/\\d{4}\\/\\d{4}/)) {
                                        currentYear = firstCell;
                                        result.years.push({
                                            year: currentYear,
                                            semester: cells[1]?.innerText.trim() || '',
                                            courses: []
                                        });
                                    }
                                    else if (firstCell.match(/[A-Z]{3}\\d{3}/) && result.years.length > 0) {
                                        result.years[result.years.length - 1].courses.push({
                                            code: firstCell,
                                            name: cells[1]?.innerText.trim() || '',
                                            grade: cells[2]?.innerText.trim() || ''
                                        });
                                    }
                                }
                            }
                            break;
                        }
                    }
                    
                    return result;
                }
            ''')
            return grades_data
            
        except Exception as e:
            print(f"Error extracting grades: {e}")
            return {}
    
    async def extract_courses(self) -> Dict[str, Any]:
        """Extract course information from personal info page"""
        try:
            if 'information' not in self.page.url:
                await self.navigate_to_courses()
            
            courses_data = await self.page.evaluate('''
                () => {
                    const result = {
                        program: '',
                        school: '',
                        semesters: []
                    };
                    
                    const text = document.body.innerText;
                    
                    const progMatch = text.match(/Program of Study:\\s*([^\\n]+)/i);
                    if (progMatch) result.program = progMatch[1].trim();
                    
                    const courseLines = text.split('\\n');
                    let currentSemester = null;
                    
                    for (const line of courseLines) {
                        if (line.match(/\\d{4}\\/\\d{4}\\s+-\\s+Semester/i)) {
                            if (currentSemester) result.semesters.push(currentSemester);
                            currentSemester = {
                                name: line.trim(),
                                courses: []
                            };
                        } else if (currentSemester && line.match(/[A-Z]{3}\\d{3}/)) {
                            const parts = line.split(/\\s+/);
                            currentSemester.courses.push({
                                code: parts[0] || '',
                                name: parts.slice(1).join(' ') || ''
                            });
                        }
                    }
                    
                    if (currentSemester) result.semesters.push(currentSemester);
                    
                    return result;
                }
            ''')
            return courses_data
            
        except Exception as e:
            print(f"Error extracting courses: {e}")
            return {}

    async def extract_timetable(self) -> Dict[str, Any]:
        """Extract timetable entries from the current portal page."""
        try:
            timetable_data = await self.page.evaluate('''
                () => {
                    const result = { entries: [] };
                    const text = document.body.innerText;
                    const lines = text.split('\n').map(line => line.trim()).filter(Boolean);

                    for (let i = 0; i < lines.length; i++) {
                        const match = lines[i].match(/^(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\\s*-?\\s*(\\d{1,2}:\\d{2}(?:am|pm|AM|PM)?(?:\\s*-\\s*\\d{1,2}:\\d{2}(?:am|pm|AM|PM)?)?).*$/);
                        if (match) {
                            result.entries.push({
                                day: match[1],
                                time: match[2],
                                course: lines[i + 1] || ''
                            });
                        }
                    }

                    const tables = document.querySelectorAll('table');
                    for (const table of tables) {
                        if (table.innerText.toLowerCase().includes('day') && table.innerText.toLowerCase().includes('time')) {
                            const rows = table.querySelectorAll('tr');
                            for (const row of rows) {
                                const cells = row.querySelectorAll('td, th');
                                if (cells.length >= 3) {
                                    result.entries.push({
                                        day: cells[0].innerText.trim(),
                                        time: cells[1].innerText.trim(),
                                        course: cells[2].innerText.trim()
                                    });
                                }
                            }
                            break;
                        }
                    }

                    return result;
                }
            ''')
            return timetable_data or {"entries": []}
        except Exception as e:
            print(f"Error extracting timetable: {e}")
            return {"entries": []}

    async def get_student_info(self) -> Dict[str, Any]:
        """Extract basic student profile information from the portal."""
        try:
            info_data = await self.page.evaluate('''
                () => {
                    const text = document.body.innerText;
                    const getMatch = (pattern) => {
                        const match = text.match(pattern);
                        return match ? match[1].trim() : '';
                    };
                    return {
                        name: getMatch(/Student Name:\\s*([^\\n]+)/i) ||
                              getMatch(/Name:\\s*([^\\n]+)/i) ||
                              getMatch(/Full Name:\\s*([^\\n]+)/i),
                        student_number: getMatch(/Student Number:\\s*(\\d+)/i) ||
                                        getMatch(/Reg Number:\\s*([A-Z0-9\\-]+)/i),
                        program: getMatch(/Program:\\s*([^\\n]+)/i) ||
                                 getMatch(/Programme:\\s*([^\\n]+)/i),
                        school: getMatch(/School:\\s*([^\\n]+)/i) ||
                                getMatch(/Faculty:\\s*([^\\n]+)/i) ||
                                getMatch(/College:\\s*([^\\n]+)/i),
                        email: getMatch(/Email:\\s*([^\\n]+)/i) ||
                               getMatch(/E-mail:\\s*([^\\n]+)/i)
                    };
                }
            ''')
            return info_data or {}
        except Exception as e:
            print(f"Error extracting student info: {e}")
            return {}

    async def navigate_to(self, page_name: str) -> Tuple[bool, str]:
        """Generic navigation method"""
        if page_name == "payments" or page_name == "balance":
            return await self.navigate_to_balance()
        elif page_name == "grades":
            return await self.navigate_to_grades()
        elif page_name == "course registration" or page_name == "courses":
            return await self.navigate_to_courses()
        else:
            return False, f"Unknown page: {page_name}"
    
    async def get_menu_items(self) -> List[str]:
        """Get all menu items from the sidebar"""
        try:
            menu_items = await self.page.evaluate('''
                () => {
                    const items = [];
                    const links = document.querySelectorAll('.sidebar a, nav a, .menu-item');
                    for (const link of links) {
                        const text = link.innerText.trim();
                        if (text && !items.includes(text)) {
                            items.push(text);
                        }
                    }
                    return items;
                }
            ''')
            return menu_items
        except Exception as e:
            print(f"Error getting menu items: {e}")
            return []
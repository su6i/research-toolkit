from src.core.ai_handler import AIHandler
from src.modules.professor_scout.scraper.base_scraper import BaseScraper
from typing import List, Dict
import requests
from bs4 import BeautifulSoup

class ResearchGateScraper(BaseScraper):
    def __init__(self):
        # We might need playwright for RG as it's heavy on JS/Anti-bot
        # For this prototype, we'll try basic requests with headers, 
        # but in production, this usually needs Playwright/Selenium.
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.114 Safari/537.36"
        }

    async def search_professor(self, professor_name: str) -> str:
        # Placeholder: In a real scenario, search RG and return profile URL
        return ""

    async def get_papers(self, profile_url: str) -> Dict:
        """
        Extracts papers from a given RG profile URL using the unified Playwright fetcher.
        Returns a dict with 'papers' list and 'total_count' int.
        """
        from src.core.web_utils import WebUtils
        from src.core.web_utils import WebUtils
        from playwright.async_api import async_playwright
        import os

        print(f"Scraping profile (via Playwright): {profile_url}")
        try:
            # We need the full HTML to find the 'Publications (X)' text
            # WebUtils.extract_all_links only gives links. 
            # Let's use fetch_page_text but we need the raw HTML for BS4 or playwright eval
            
            # Implementation: Use a temporary browser to get total count + links
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                storage_path = "data/auth_state.json"
                context_args = {"user_agent": "Mozilla/5.0"}
                if os.path.exists(storage_path): context_args["storage_state"] = storage_path
                
                context = await browser.new_context(**context_args)
                page = await context.new_page()
                await page.goto(profile_url, wait_until="networkidle")
                
                # 1. Total Count extraction
                total_count = await page.evaluate('''() => {
                    const el = Array.from(document.querySelectorAll('div, span, h2')).find(e => e.innerText.includes('Publications ('));
                    if (el) {
                        const match = el.innerText.match(/\\((\\d+)\\)/);
                        return match ? parseInt(match[1]) : 0;
                    }
                    return 0;
                }''')

                # 2. Extract papers (links + titles)
                papers_data = await page.evaluate('''() => {
                    return Array.from(document.querySelectorAll('a'))
                        .filter(a => a.href.includes('/publication/'))
                        .map(a => ({ title: a.innerText, link: a.href }));
                }''')
                
                await browser.close()

            papers = []
            seen_titles = set()
            for p in papers_data:
                title = p['title'].strip()
                url = p['link']
                if len(title) > 10 and title not in seen_titles:
                    if not any(x in title.lower() for x in ['download', 'request', 'follow', 'share', 'citing']):
                        seen_titles.add(title)
                        papers.append({"title": title, "link": url})

            return {
                "papers": papers[:20],
                "total_count": total_count or len(papers)
            }

        except Exception as e:
            print(f"Error scraping RG: {e}")
            return {"papers": [], "total_count": 0}

import requests
from bs4 import BeautifulSoup
import re
import os
from typing import List

class WebUtils:
    @staticmethod
    def extract_urls(text: str) -> List[str]:
        """
        Extracts all URLs from a given text.
        """
        url_pattern = r'https?://(?:[-\w.]|(?:%[\da-fA-F]{2}))+'
        return re.findall(url_pattern, text)

    @staticmethod
    async def fetch_page_text(url: str, retries: int = 2) -> str:
        """
        Fetches the content of a URL using Playwright for robust extraction.
        Bypasses 403 Forbidden errors and handles JS-heavy sites.
        """
        from playwright.async_api import async_playwright
        import asyncio
        
        for attempt in range(retries + 1):
            try:
                async with async_playwright() as p:
                    browser = await p.chromium.launch(headless=True)
                    
                    # Check for auth state
                    storage_state = "data/auth_state.json"
                    if not os.path.exists(storage_state):
                        storage_state = None
                    else:
                        print("🔑 Using authenticated session from data/auth_state.json")

                    # Use a specific user agent and context
                    context = await browser.new_context(
                        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
                        storage_state=storage_state
                    )
                    page = await context.new_page()
                    
                    # Apply stealth logic if available to bypass Cloudflare/RG checks
                    try:
                        from playwright_stealth import stealth_async
                        await stealth_async(page)
                    except ImportError:
                        pass
                    
                    # Try to navigate with increased timeout
                    await page.goto(url, wait_until="domcontentloaded", timeout=40000)
                    
                    # Check for "Just a moment..." Cloudflare interstitial
                    # If detected, we can't solve it automatically easily.
                    # Best strategy: Wait a bit, check again, if still there -> Fail this attempt to trigger retry with new context
                    
                    for _ in range(3): # Wait up to 15s for redirect
                        content = await page.content()
                        if "Just a moment" not in content and "Challenge Validation" not in content:
                           break
                        print(f"⚠️ Cloudflare challenge detected for {url}. Waiting 5s...")
                        await asyncio.sleep(5)
                    
                    content = await page.content()
                    if "Just a moment" in content or "Challenge Validation" in content:
                        print("❌ Cloudflare challenge persisted. Aborting this attempt.")
                        await browser.close()
                        continue # Try next attempt with new context

                    # Small wait to let JS settle
                    await asyncio.sleep(3)
                    
                    # Extract text and title
                    title = await page.title()
                    text = await page.evaluate("() => document.body.innerText")
                    
                    await browser.close()
                    
                    # Validate content
                    if "Just a moment..." in title or len(text) < 100:
                         print("❌ Page content invalid (Security block or empty).")
                         continue

                    # Clean text
                    lines = (line.strip() for line in text.splitlines())
                    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
                    clean_text = '\n'.join(chunk for chunk in chunks if chunk)
                    
                    if not clean_text or len(clean_text) < 50:
                         continue

                    return f"Title: {title}\n\n{clean_text[:10000]}"
                    
            except Exception as e:
                print(f"Playwright error fetching {url} (Attempt {attempt+1}/{retries+1}): {e}")
                if attempt == retries:
                    # Final fallback to requests
                    try:
                        headers = {'User-Agent': 'Mozilla/5.0'}
                        response = requests.get(url, headers=headers, timeout=10)
                        soup = BeautifulSoup(response.text, 'html.parser')
                        return soup.get_text()[:5000]
                    except:
                        return ""
                await asyncio.sleep(2) # Wait before retry
        
        print(f"❌ Failed to fetch {url} after {retries + 1} attempts.")
        return None

    @staticmethod
    def search(query: str, max_results: int = 5) -> List[dict]:
        """
        Performs a web search using DDGS.
        Returns a list of dicts with 'title', 'href', 'body'.
        """
        from duckduckgo_search import DDGS
        try:
            with DDGS() as ddgs:
                results = [r for r in ddgs.text(query, max_results=max_results)]
                return results
        except Exception as e:
            print(f"Search error for '{query}': {e}")
            return []

    @staticmethod
    async def extract_all_links(url: str) -> List[dict]:
        """
        Visits a URL using Playwright and extracts all links with their surrounding text/titles.
        Useful for recursive discovery.
        """
        from playwright.async_api import async_playwright
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                
                # Check for auth state
                storage_state = "data/auth_state.json"
                if not os.path.exists(storage_state):
                    storage_state = None
                
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
                    storage_state=storage_state
                )
                page = await context.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=15000)
                
                # Extract all anchor tags with href, text, and title
                links_data = await page.evaluate("""
                    () => Array.from(document.querySelectorAll('a[href]')).map(a => ({
                        text: a.innerText.trim(),
                        url: a.href,
                        title: a.title || ''
                    }))
                """)
                
                await browser.close()
                
                # Filter and absolute URLs
                filtered_links = []
                for link in links_data:
                    href = link['url']
                    if not href.startswith('http'): continue
                    # Avoid duplications or useless links (like logout, login)
                    if any(x in href.lower() for x in ['login', 'signup', 'share', 'facebook', 'twitter']):
                        continue
                    
                    filtered_links.append({
                        'text': link['text'],
                        'url': href,
                        'title': link['title']
                    })
                    
                return filtered_links
                    
        except Exception as e:
            print(f"Extraction error for {url}: {e}")
            # Minimal fallback to requests
            try:
                headers = {'User-Agent': 'Mozilla/5.0'}
                response = requests.get(url, headers=headers, timeout=5)
                soup = BeautifulSoup(response.text, 'html.parser')
                return [{'url': a['href'], 'text': a.text.strip()} for a in soup.find_all('a', href=True) if a['href'].startswith('http')]
            except:
                return []

"""
ResearchGate Scraper — Playwright-based, session-persistent.

Public profiles are accessible without login. Login is optional but improves
access to contact details and full publication lists.

Session is persisted at data/rg_auth.json. To login run:
    uv run python main.py rg-login
"""
import asyncio
import os
import json
import re
from typing import Dict, List
from urllib.parse import quote

from src.modules.professor_scout.scraper.base_scraper import BaseScraper
from src.core.logger import get_logger

_log = get_logger("rg_scraper")

_AUTH_STATE_PATH = "data/rg_auth.json"
_PROFILE_SEARCH_URL = "https://www.researchgate.net/search/researcher"
_STEALTH_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


class ResearchGateScraper(BaseScraper):
    """
    Playwright-based ResearchGate scraper.
    Works without login for public profiles; login persists session to disk.
    """

    def __init__(self, auth_state: str = _AUTH_STATE_PATH):
        self.auth_state_path = auth_state

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def search_professor(self, professor_name: str) -> str:
        """Search RG for professor by name, return profile URL or empty string."""
        try:
            return await self._search(professor_name)
        except Exception as e:
            _log.warning("RG search failed for %s: %s", professor_name, e)
            return ""

    async def get_papers(self, profile_url: str) -> Dict:
        """
        Scrape public paper list from a RG profile URL.
        Returns {"papers": [{title, link}], "total_count": N}
        """
        try:
            return await self._scrape_profile(profile_url)
        except Exception as e:
            _log.warning("RG scrape failed for %s: %s", profile_url, e)
            return {"papers": [], "total_count": 0}

    # ------------------------------------------------------------------
    # Login (interactive — saves session to disk)
    # ------------------------------------------------------------------

    @classmethod
    async def interactive_login(cls) -> bool:
        """
        Opens a visible Chromium window for the user to log in.
        Saves session state so future headless runs use it.
        """
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            print("playwright not installed. Run: uv add playwright && playwright install chromium")
            return False

        os.makedirs(os.path.dirname(_AUTH_STATE_PATH), exist_ok=True)
        print("Opening browser — log in to ResearchGate, then close the tab.")

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=False, slow_mo=100)
            context = await browser.new_context(user_agent=_STEALTH_UA)
            page = await context.new_page()
            await page.goto("https://www.researchgate.net/login")
            # Wait until user navigates away from login page (manual login)
            await page.wait_for_url(
                lambda url: "researchgate.net" in url and "/login" not in url,
                timeout=120_000,
            )
            await context.storage_state(path=_AUTH_STATE_PATH)
            await browser.close()

        print(f"Session saved to {_AUTH_STATE_PATH}")
        return True

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _browser_context(self, pw):
        context_args = {
            "user_agent": _STEALTH_UA,
            "locale": "en-US",
            "viewport": {"width": 1280, "height": 900},
            "extra_http_headers": {
                "Accept-Language": "en-US,en;q=0.9",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        }
        if os.path.exists(self.auth_state_path):
            context_args["storage_state"] = self.auth_state_path
            _log.debug("Using saved RG session from %s", self.auth_state_path)

        return await pw.chromium.launch(headless=True), context_args

    async def _search(self, professor_name: str) -> str:
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            _log.error("playwright not installed")
            return ""

        async with async_playwright() as pw:
            browser, ctx_args = await self._browser_context(pw)
            try:
                context = await browser.new_context(**ctx_args)
                page = await context.new_page()
                await page.goto(
                    f"{_PROFILE_SEARCH_URL}?q={quote(professor_name)}",
                    wait_until="domcontentloaded",
                    timeout=20_000,
                )
                await asyncio.sleep(1.5)  # let JS render

                # Try structured search result links first
                profile_url = await page.evaluate("""() => {
                    const links = Array.from(document.querySelectorAll('a[href*="/profile/"]'));
                    if (links.length > 0) return links[0].href;
                    return '';
                }""")
                return profile_url or ""
            finally:
                await browser.close()

    async def _scrape_profile(self, profile_url: str) -> Dict:
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            _log.error("playwright not installed")
            return {"papers": [], "total_count": 0}

        async with async_playwright() as pw:
            browser, ctx_args = await self._browser_context(pw)
            try:
                context = await browser.new_context(**ctx_args)
                page = await context.new_page()
                await page.goto(profile_url, wait_until="domcontentloaded", timeout=25_000)
                await asyncio.sleep(2.0)

                total_count = await page.evaluate("""() => {
                    const el = Array.from(document.querySelectorAll('*'))
                        .find(e => /Publications\\s*\\(\\d+\\)/.test(e.innerText || ''));
                    if (el) {
                        const m = (el.innerText || '').match(/\\((\\d+)\\)/);
                        return m ? parseInt(m[1]) : 0;
                    }
                    return 0;
                }""")

                papers_raw = await page.evaluate("""() => {
                    return Array.from(document.querySelectorAll('a[href*="/publication/"]'))
                        .map(a => ({ title: (a.innerText || '').trim(), link: a.href }))
                        .filter(p => p.title.length > 10);
                }""")

                seen, papers = set(), []
                _skip = {"download", "request", "follow", "share", "citing", "read more"}
                for p in papers_raw:
                    t = p["title"]
                    if t.lower() in seen:
                        continue
                    if any(s in t.lower() for s in _skip):
                        continue
                    seen.add(t.lower())
                    papers.append({"title": t, "link": p["link"]})

                return {
                    "papers": papers[:25],
                    "total_count": total_count or len(papers),
                }
            finally:
                await browser.close()


# ---------------------------------------------------------------------------
# Convenience sync wrapper
# ---------------------------------------------------------------------------

def scrape_professor_sync(name: str) -> Dict:
    scraper = ResearchGateScraper()
    url = asyncio.run(scraper.search_professor(name))
    if not url:
        return {"name": name, "profile_url": "", "papers": [], "total_count": 0}
    papers = asyncio.run(scraper.get_papers(url))
    return {"name": name, "profile_url": url, **papers}

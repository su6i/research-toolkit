import asyncio
from datetime import datetime
from typing import List
from .base import BaseConnector, SourceItem


class IndieHackersConnector(BaseConnector):
    name = "indiehackers"
    _BASE = "https://www.indiehackers.com"

    async def search(self, query: str, max_results: int = 20) -> List[SourceItem]:
        """
        IndieHackers has no public API.
        We scrape their search page via Playwright.
        """
        from playwright.async_api import async_playwright

        url = f"{self._BASE}/search?q={query.replace(' ', '+')}"
        items = []

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                               "AppleWebKit/537.36 (KHTML, like Gecko) "
                               "Chrome/121.0.0.0 Safari/537.36"
                )
                page = await context.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await asyncio.sleep(3)

                # Extract post cards
                posts = await page.evaluate("""
                    () => {
                        const cards = document.querySelectorAll('[class*="post"], article, [data-testid*="post"]');
                        return Array.from(cards).slice(0, 30).map(card => {
                            const titleEl = card.querySelector('h2, h3, [class*="title"]');
                            const linkEl  = card.querySelector('a[href]');
                            const metaEl  = card.querySelector('[class*="meta"], [class*="author"], time');
                            const voteEl  = card.querySelector('[class*="vote"], [class*="like"], [class*="upvote"]');
                            const descEl  = card.querySelector('p, [class*="body"], [class*="excerpt"]');
                            return {
                                title   : titleEl ? titleEl.innerText.trim() : '',
                                url     : linkEl  ? linkEl.href              : '',
                                author  : metaEl  ? metaEl.innerText.trim()  : '',
                                votes   : voteEl  ? voteEl.innerText.trim()  : '0',
                                excerpt : descEl  ? descEl.innerText.trim()  : '',
                            };
                        }).filter(p => p.title && p.url);
                    }
                """)
                await browser.close()

                for i, post in enumerate(posts[:max_results]):
                    slug = post["url"].split("/")[-1] or str(i)
                    try:
                        votes = int("".join(filter(str.isdigit, post["votes"])) or "0")
                    except ValueError:
                        votes = 0

                    items.append(SourceItem(
                        source=self.name,
                        source_id=slug,
                        title=post["title"],
                        url=post["url"] if post["url"].startswith("http") else self._BASE + post["url"],
                        description=post["excerpt"],
                        author=post["author"],
                        likes=votes,
                        views=votes,
                        search_query=query,
                        raw_data=post,
                    ))

        except Exception as e:
            print(f"[IndieHackers] Scraping error: {e}")

        return items

    async def get_trending(self, topic: str = "", max_results: int = 20) -> List[SourceItem]:
        """Scrape the main feed (top posts)."""
        from playwright.async_api import async_playwright

        url = f"{self._BASE}/posts/top/month"
        items = []
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                               "AppleWebKit/537.36 (KHTML, like Gecko) "
                               "Chrome/121.0.0.0 Safari/537.36"
                )
                page = await context.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await asyncio.sleep(3)

                posts = await page.evaluate("""
                    () => {
                        const items = document.querySelectorAll('[class*="feed-item"], [class*="post-item"], article');
                        return Array.from(items).slice(0, 30).map(el => {
                            const a = el.querySelector('a[href]');
                            const h = el.querySelector('h2,h3,[class*="title"]');
                            const v = el.querySelector('[class*="vote"],[class*="like"]');
                            const d = el.querySelector('p,[class*="excerpt"]');
                            return {
                                title : h ? h.innerText.trim() : (a ? a.innerText.trim() : ''),
                                url   : a ? a.href : '',
                                votes : v ? v.innerText.trim() : '0',
                                desc  : d ? d.innerText.trim() : '',
                            };
                        }).filter(x => x.title && x.url);
                    }
                """)
                await browser.close()

                for i, post in enumerate(posts[:max_results]):
                    if topic and topic.lower() not in post["title"].lower() and topic.lower() not in post["desc"].lower():
                        continue
                    slug = post["url"].split("/")[-1] or f"trending-{i}"
                    try:
                        votes = int("".join(filter(str.isdigit, post["votes"])) or "0")
                    except ValueError:
                        votes = 0

                    items.append(SourceItem(
                        source=self.name,
                        source_id=slug,
                        title=post["title"],
                        url=post["url"] if post["url"].startswith("http") else self._BASE + post["url"],
                        description=post["desc"],
                        likes=votes,
                        views=votes,
                        search_query=topic or "trending",
                        raw_data=post,
                    ))
        except Exception as e:
            print(f"[IndieHackers] Trending scrape error: {e}")

        return items

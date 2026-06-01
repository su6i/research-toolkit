import os
import asyncio
import aiohttp
from datetime import datetime
from typing import List
from .base import BaseConnector, SourceItem


class RedditConnector(BaseConnector):
    name = "reddit"
    _TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
    _BASE = "https://oauth.reddit.com"

    def __init__(self):
        self._client_id = os.getenv("REDDIT_CLIENT_ID", "")
        self._client_secret = os.getenv("REDDIT_CLIENT_SECRET", "")
        self._user_agent = os.getenv("REDDIT_USER_AGENT", "IdeaFinder/1.0")
        self._token: str = ""

    async def _get_token(self) -> str:
        if self._token:
            return self._token
        if not self._client_id or not self._client_secret:
            return ""
        auth = aiohttp.BasicAuth(self._client_id, self._client_secret)
        async with aiohttp.ClientSession() as session:
            async with session.post(
                self._TOKEN_URL,
                data={"grant_type": "client_credentials"},
                auth=auth,
                headers={"User-Agent": self._user_agent},
            ) as resp:
                if resp.status != 200:
                    print(f"[Reddit] Token fetch failed: {resp.status}")
                    return ""
                data = await resp.json()
        self._token = data.get("access_token", "")
        return self._token

    async def search(self, query: str, max_results: int = 20) -> List[SourceItem]:
        token = await self._get_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "User-Agent": self._user_agent,
        }
        params = {
            "q": query,
            "sort": "top",
            "t": "year",
            "limit": min(max_results, 100),
            "type": "link",
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{self._BASE}/search", params=params, headers=headers
            ) as resp:
                if resp.status != 200:
                    print(f"[Reddit] Search failed: {resp.status}")
                    return []
                data = await resp.json()

        return self._parse_listing(data, query)

    async def get_trending(self, topic: str = "", max_results: int = 20) -> List[SourceItem]:
        """Hot posts from a specific subreddit or r/all."""
        subreddit = topic if topic else "all"
        token = await self._get_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "User-Agent": self._user_agent,
        }
        params = {"limit": min(max_results, 100)}
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{self._BASE}/r/{subreddit}/hot",
                params=params,
                headers=headers,
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
        return self._parse_listing(data, f"trending:{subreddit}")

    def _parse_listing(self, data: dict, query: str) -> List[SourceItem]:
        items = []
        for child in data.get("data", {}).get("children", []):
            p = child.get("data", {})
            post_id = p.get("id", "")

            published = None
            ts = p.get("created_utc")
            if ts:
                published = datetime.utcfromtimestamp(ts)

            items.append(SourceItem(
                source=self.name,
                source_id=post_id,
                title=p.get("title", ""),
                url=f"https://www.reddit.com{p.get('permalink', '')}",
                description=p.get("selftext", "")[:1000],
                author=p.get("author", ""),
                tags=[p.get("subreddit", ""), p.get("link_flair_text", "")],
                likes=p.get("score", 0),
                views=p.get("score", 0),
                comments=p.get("num_comments", 0),
                search_query=query,
                published_at=published,
                raw_data=p,
            ))
        return items

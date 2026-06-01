import os
import asyncio
import aiohttp
from datetime import datetime
from typing import List
from .base import BaseConnector, SourceItem


class GitHubConnector(BaseConnector):
    name = "github"
    _BASE = "https://api.github.com"

    def __init__(self):
        token = os.getenv("GITHUB_TOKEN", "")
        self._headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            self._headers["Authorization"] = f"Bearer {token}"

    async def search(self, query: str, max_results: int = 20) -> List[SourceItem]:
        per_page = min(max_results, 30)
        url = f"{self._BASE}/search/repositories"
        params = {
            "q": query,
            "sort": "stars",
            "order": "desc",
            "per_page": per_page,
        }
        async with aiohttp.ClientSession(headers=self._headers) as session:
            async with session.get(url, params=params) as resp:
                if resp.status != 200:
                    print(f"[GitHub] Search failed: {resp.status}")
                    return []
                data = await resp.json()

        items = []
        for repo in data.get("items", [])[:max_results]:
            published = None
            if repo.get("created_at"):
                published = datetime.fromisoformat(repo["created_at"].replace("Z", "+00:00"))

            items.append(SourceItem(
                source=self.name,
                source_id=str(repo["id"]),
                title=repo["full_name"],
                url=repo["html_url"],
                description=repo.get("description") or "",
                author=repo["owner"]["login"],
                tags=repo.get("topics", []),
                stars=repo.get("stargazers_count", 0),
                forks=repo.get("forks_count", 0),
                likes=repo.get("stargazers_count", 0),  # stars = likes for GitHub
                comments=repo.get("open_issues_count", 0),
                language=repo.get("language") or "en",
                search_query=query,
                published_at=published,
                raw_data=repo,
            ))
        return items

    async def get_trending(self, topic: str = "", max_results: int = 20) -> List[SourceItem]:
        """Trending = high-star repos created in the last 30 days."""
        from datetime import timedelta
        since = (datetime.utcnow() - timedelta(days=30)).strftime("%Y-%m-%d")
        q = f"{topic} created:>{since}" if topic else f"stars:>100 created:>{since}"
        return await self.search(q, max_results)

import os
import aiohttp
from datetime import datetime
from typing import List
from .base import BaseConnector, SourceItem

_GQL_URL = "https://api.producthunt.com/v2/api/graphql"

_SEARCH_QUERY = """
query($query: String!, $first: Int!) {
  posts(first: $first, order: VOTES, search: {query: $query}) {
    edges {
      node {
        id slug name tagline url
        votesCount commentsCount
        topics { edges { node { name } } }
        createdAt
        thumbnail { url }
        user { name }
      }
    }
  }
}
"""

_TRENDING_QUERY = """
query($first: Int!) {
  posts(first: $first, order: VOTES, postedAfter: $after) {
    edges {
      node {
        id slug name tagline url
        votesCount commentsCount
        topics { edges { node { name } } }
        createdAt
        thumbnail { url }
        user { name }
      }
    }
  }
}
"""


class ProductHuntConnector(BaseConnector):
    name = "producthunt"

    def __init__(self):
        self._token = os.getenv("PRODUCTHUNT_API_TOKEN", "")

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _parse_nodes(self, nodes: list, query: str) -> List[SourceItem]:
        items = []
        for node in nodes:
            topics = [e["node"]["name"] for e in node.get("topics", {}).get("edges", [])]
            published = None
            if node.get("createdAt"):
                published = datetime.fromisoformat(node["createdAt"].replace("Z", "+00:00"))

            items.append(SourceItem(
                source=self.name,
                source_id=node["id"],
                title=node["name"],
                url=node.get("url") or f"https://www.producthunt.com/posts/{node['slug']}",
                description=node.get("tagline", ""),
                author=node.get("user", {}).get("name", ""),
                tags=topics,
                likes=node.get("votesCount", 0),
                views=node.get("votesCount", 0),
                comments=node.get("commentsCount", 0),
                thumbnail_url=(node.get("thumbnail") or {}).get("url", ""),
                search_query=query,
                published_at=published,
                raw_data=node,
            ))
        return items

    async def search(self, query: str, max_results: int = 20) -> List[SourceItem]:
        if not self._token:
            print("[ProductHunt] PRODUCTHUNT_API_TOKEN not set.")
            return []

        payload = {
            "query": _SEARCH_QUERY,
            "variables": {"query": query, "first": min(max_results, 50)},
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(_GQL_URL, json=payload, headers=self._headers()) as resp:
                if resp.status != 200:
                    print(f"[ProductHunt] API error: {resp.status}")
                    return []
                data = await resp.json()

        edges = data.get("data", {}).get("posts", {}).get("edges", [])
        nodes = [e["node"] for e in edges]
        return self._parse_nodes(nodes, query)

    async def get_trending(self, topic: str = "", max_results: int = 20) -> List[SourceItem]:
        from datetime import timedelta
        since = (datetime.utcnow() - timedelta(days=7)).strftime("%Y-%m-%dT00:00:00Z")

        if topic:
            return await self.search(topic, max_results)

        if not self._token:
            return []

        payload = {
            "query": _TRENDING_QUERY,
            "variables": {"first": min(max_results, 50), "after": since},
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(_GQL_URL, json=payload, headers=self._headers()) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()

        edges = data.get("data", {}).get("posts", {}).get("edges", [])
        nodes = [e["node"] for e in edges]
        return self._parse_nodes(nodes, "trending")

import os
import aiohttp
from datetime import datetime
from typing import List, Optional
from .base import BaseConnector, SourceItem


class YouTubeConnector(BaseConnector):
    name = "youtube"
    _BASE = "https://www.googleapis.com/youtube/v3"

    def __init__(self):
        self._api_key = os.getenv("YOUTUBE_API_KEY", "")

    async def search(
        self,
        query: str,
        max_results: int = 20,
        language: Optional[str] = None,
        region: Optional[str] = None,
    ) -> List[SourceItem]:
        if not self._api_key:
            print("[YouTube] YOUTUBE_API_KEY not set.")
            return []

        params = {
            "part": "snippet",
            "q": query,
            "type": "video",
            "maxResults": min(max_results, 50),
            "order": "viewCount",
            "key": self._api_key,
        }
        if language:
            params["relevanceLanguage"] = language   # e.g. "fa", "en", "de"
        if region:
            params["regionCode"] = region            # e.g. "IR", "US", "DE"
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{self._BASE}/search", params=params) as resp:
                if resp.status != 200:
                    print(f"[YouTube] Search failed: {resp.status} — {await resp.text()}")
                    return []
                data = await resp.json()

        video_ids = [item["id"]["videoId"] for item in data.get("items", []) if item["id"].get("videoId")]
        if not video_ids:
            return []

        stats = await self._fetch_stats(video_ids)
        items = []
        for item in data.get("items", []):
            vid_id = item["id"].get("videoId")
            if not vid_id:
                continue
            snippet = item["snippet"]
            stat = stats.get(vid_id, {})

            published = None
            if snippet.get("publishedAt"):
                published = datetime.fromisoformat(snippet["publishedAt"].replace("Z", "+00:00"))

            items.append(SourceItem(
                source=self.name,
                source_id=vid_id,
                title=snippet.get("title", ""),
                url=f"https://www.youtube.com/watch?v={vid_id}",
                description=snippet.get("description", ""),
                author=snippet.get("channelTitle", ""),
                tags=[snippet.get("channelTitle", "")],
                thumbnail_url=snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
                views=int(stat.get("viewCount", 0)),
                likes=int(stat.get("likeCount", 0)),
                comments=int(stat.get("commentCount", 0)),
                search_query=query,
                published_at=published,
                raw_data={**snippet, **stat},
            ))
        return items

    async def _fetch_stats(self, video_ids: List[str]) -> dict:
        params = {
            "part": "statistics",
            "id": ",".join(video_ids),
            "key": self._api_key,
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{self._BASE}/videos", params=params) as resp:
                if resp.status != 200:
                    return {}
                data = await resp.json()
        return {v["id"]: v.get("statistics", {}) for v in data.get("items", [])}

    async def get_trending(self, topic: str = "", max_results: int = 20) -> List[SourceItem]:
        if topic:
            return await self.search(topic, max_results)

        if not self._api_key:
            return []
        params = {
            "part": "snippet,statistics",
            "chart": "mostPopular",
            "regionCode": "US",
            "maxResults": min(max_results, 50),
            "key": self._api_key,
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{self._BASE}/videos", params=params) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()

        items = []
        for v in data.get("items", []):
            snippet = v["snippet"]
            stat = v.get("statistics", {})
            published = None
            if snippet.get("publishedAt"):
                published = datetime.fromisoformat(snippet["publishedAt"].replace("Z", "+00:00"))

            items.append(SourceItem(
                source=self.name,
                source_id=v["id"],
                title=snippet.get("title", ""),
                url=f"https://www.youtube.com/watch?v={v['id']}",
                description=snippet.get("description", ""),
                author=snippet.get("channelTitle", ""),
                tags=snippet.get("tags", []),
                thumbnail_url=snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
                views=int(stat.get("viewCount", 0)),
                likes=int(stat.get("likeCount", 0)),
                comments=int(stat.get("commentCount", 0)),
                search_query="trending",
                published_at=published,
                raw_data={**snippet, **stat},
            ))
        return items

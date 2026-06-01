import aiohttp
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import List
from .base import BaseConnector, SourceItem

_NS = "http://www.w3.org/2005/Atom"


class ArxivConnector(BaseConnector):
    name = "arxiv"
    _BASE = "https://export.arxiv.org/api/query"

    async def search(self, query: str, max_results: int = 20) -> List[SourceItem]:
        params = {
            "search_query": f"all:{query}",
            "start": 0,
            "max_results": max_results,
            "sortBy": "relevance",
            "sortOrder": "descending",
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(self._BASE, params=params) as resp:
                if resp.status != 200:
                    print(f"[arXiv] Request failed: {resp.status}")
                    return []
                xml_text = await resp.text()

        return self._parse(xml_text, query)

    def _parse(self, xml_text: str, query: str) -> List[SourceItem]:
        root = ET.fromstring(xml_text)
        items = []

        for entry in root.findall(f"{{{_NS}}}entry"):
            arxiv_id = (entry.findtext(f"{{{_NS}}}id") or "").strip()
            arxiv_id = arxiv_id.split("/abs/")[-1]  # keep only e.g. 2401.12345

            title = (entry.findtext(f"{{{_NS}}}title") or "").replace("\n", " ").strip()
            abstract = (entry.findtext(f"{{{_NS}}}summary") or "").replace("\n", " ").strip()

            authors = [
                a.findtext(f"{{{_NS}}}name") or ""
                for a in entry.findall(f"{{{_NS}}}author")
            ]

            published_str = entry.findtext(f"{{{_NS}}}published") or ""
            published = None
            if published_str:
                try:
                    published = datetime.fromisoformat(published_str.replace("Z", "+00:00"))
                except ValueError:
                    pass

            categories = [
                c.get("term", "")
                for c in entry.findall("{http://arxiv.org/schemas/atom}category")
            ]
            if not categories:
                categories = [
                    c.get("term", "")
                    for c in entry.findall("{http://www.w3.org/2005/Atom}category")
                ]

            pdf_url = ""
            for link in entry.findall(f"{{{_NS}}}link"):
                if link.get("title") == "pdf":
                    pdf_url = link.get("href", "")

            items.append(SourceItem(
                source=self.name,
                source_id=arxiv_id,
                title=title,
                url=f"https://arxiv.org/abs/{arxiv_id}",
                description=abstract,
                full_text=abstract,
                author=", ".join(authors[:3]) + (" et al." if len(authors) > 3 else ""),
                tags=categories,
                search_query=query,
                published_at=published,
                raw_data={
                    "pdf_url": pdf_url,
                    "authors": authors,
                    "categories": categories,
                },
            ))
        return items

    async def get_trending(self, topic: str = "", max_results: int = 20) -> List[SourceItem]:
        """Trending = most recent papers in a topic."""
        params = {
            "search_query": f"all:{topic}" if topic else "cat:cs.AI",
            "start": 0,
            "max_results": max_results,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(self._BASE, params=params) as resp:
                if resp.status != 200:
                    return []
                xml_text = await resp.text()
        return self._parse(xml_text, topic or "trending")

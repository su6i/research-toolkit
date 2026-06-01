from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from datetime import datetime


@dataclass
class SourceItem:
    """Standardized data model for any scraped item across all sources."""
    source: str           # 'youtube', 'github', 'arxiv', 'reddit', 'producthunt', 'indiehackers'
    source_id: str        # Original ID from the source platform
    title: str
    url: str

    description: str = ""
    author: str = ""
    tags: List[str] = field(default_factory=list)

    # Engagement metrics (universal)
    views: int = 0
    likes: int = 0
    comments: int = 0

    # Source-specific metrics
    stars: int = 0        # GitHub repos
    forks: int = 0        # GitHub repos
    citations: int = 0    # Academic papers

    # Content
    full_text: str = ""   # Transcript / abstract / README
    language: str = "en"
    thumbnail_url: str = ""

    # Query context
    search_query: str = ""

    # Timestamps
    published_at: Optional[datetime] = None
    scraped_at: datetime = field(default_factory=datetime.utcnow)

    # Full raw payload from the API / scraper
    raw_data: Dict[str, Any] = field(default_factory=dict)


class BaseConnector(ABC):
    """
    Abstract base class for all source connectors.
    To add a new source, subclass this and implement `search`.
    Optionally override `get_trending` if the source has a trending endpoint.
    """
    name: str = ""   # Must be set in subclass, e.g. 'youtube'

    @abstractmethod
    async def search(self, query: str, max_results: int = 20) -> List[SourceItem]:
        """Search the source for items matching the query."""
        pass

    async def get_trending(self, topic: str = "", max_results: int = 20) -> List[SourceItem]:
        """
        Return trending items. Default: delegates to search with the topic.
        Override in subclasses that have a native trending endpoint.
        """
        return await self.search(topic or "trending", max_results)

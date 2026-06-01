"""
Connector registry.
To add a new source:
  1. Create connectors/mysource.py with a class that extends BaseConnector
  2. Add it to the REGISTRY dict below — that's all.
"""
from .base import BaseConnector, SourceItem
from .github import GitHubConnector
from .youtube import YouTubeConnector
from .arxiv import ArxivConnector
from .reddit import RedditConnector
from .producthunt import ProductHuntConnector
from .indiehackers import IndieHackersConnector

REGISTRY: dict[str, type[BaseConnector]] = {
    "github":       GitHubConnector,
    "youtube":      YouTubeConnector,
    "arxiv":        ArxivConnector,
    "reddit":       RedditConnector,
    "producthunt":  ProductHuntConnector,
    "indiehackers": IndieHackersConnector,
}

__all__ = ["BaseConnector", "SourceItem", "REGISTRY"]

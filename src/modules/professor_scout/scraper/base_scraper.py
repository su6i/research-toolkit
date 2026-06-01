from abc import ABC, abstractmethod
from typing import List, Dict

class BaseScraper(ABC):
    @abstractmethod
    async def search_professor(self, professor_name: str) -> str:
        """
        Searches for a professor's profile url.
        """
        pass

    @abstractmethod
    async def get_papers(self, profile_url: str) -> List[Dict]:
        """
        Extracts paper metadata (title, abstract, download_link) from a profile.
        Returns a list of dictionaries.
        """
        pass

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional


class BaseAgent(ABC):
    name: str = ""

    @abstractmethod
    async def run(self, query: str, context: Optional[Dict] = None) -> Dict[str, Any]:
        """Execute the agent's task and return a result dict."""
        pass

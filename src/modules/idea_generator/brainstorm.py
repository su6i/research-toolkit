from src.core.ai_handler import AIHandler
from typing import List, Dict

class Brainstormer:
    def __init__(self, ai_handler: AIHandler):
        self.ai = ai_handler

    async def generate_topics(self, keywords: List[str], count: int = 10) -> List[Dict]:
        """
        Generates research topics based on keywords.
        """
        keywords_str = ", ".join(keywords)
        prompt = self.ai.get_prompt("brainstorming", count=count, keywords=keywords_str)
        if not prompt:
             return []
        
        response = await self.ai.generate_response(prompt, system_instruction="You are a research mentor identifying gaps in current literature.")
        
        # Simple parser (in production, request JSON)
        topics = []
        lines = response.split('\n')
        for line in lines:
            if line.strip() and (line[0].isdigit() or line.startswith('-')):
                topics.append({"raw_text": line.strip()})
                
        return topics

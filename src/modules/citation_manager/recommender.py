from ...core.ai_handler import AIHandler
from typing import List

class CitationRecommender:
    def __init__(self, ai_handler: AIHandler):
        self.ai = ai_handler

    async def recommend_citations(self, text_segment: str, context: str = "") -> List[str]:
        """
        Suggests relevant papers for a specific text segment.
        Note: Real-world implementation requires access to a search index. 
        Here we use AI to 'hallucinate' likely seminal papers (sanity checked later) 
        or formulate search queries for the user.
        """
        prompt = f"""
        I am writing a paper. For this segment:
        "{text_segment}"
        
        Context: {context}
        
        Suggest 3 seminal, real-world academic references that support this statement.
        Provide Title and Author.
        """
        
        suggestions = await self.ai.generate_response(prompt, system_instruction="You are a research assistant. Suggest ONLY real, verifiable papers.")
        return suggestions

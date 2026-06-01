from ...core.ai_handler import AIHandler

class JournalRecommender:
    def __init__(self, ai_handler: AIHandler):
        self.ai = ai_handler

    async def suggest_journals(self, title: str, abstract: str) -> str:
        """
        Suggests journals based on the paper's content.
        """
        prompt = f"""
        Based on this Abstract, suggest 5 suitable academic journals for publication.
        Title: {title}
        Abstract: {abstract}
        
        For each journal, estimate the Impact Factor range and suitability reason.
        """
        
        return await self.ai.generate_response(prompt, system_instruction="You are an academic publishing consultant.")

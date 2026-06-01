from ...core.ai_handler import AIHandler

class SubmissionGenerator:
    def __init__(self, ai_handler: AIHandler):
        self.ai = ai_handler

    async def generate_cover_letter(self, journal_name: str, paper_title: str, abstract: str, author_bio: str) -> str:
        """
        Generates a tailored cover letter.
        """
        prompt = f"""
        Write a professional cover letter for the journal "{journal_name}".
        Msg to Editor: We are submitting our manuscript "{paper_title}".
        Abstract: {abstract}
        Author Bio: {author_bio}
        
        Highlight the novelty and fit for the journal.
        """
        return await self.ai.generate_response(prompt, system_instruction="You are an academic copywriter.")

    async def generate_sop(self, university_name: str, research_interests: str) -> str:
        """
        Generates a Statement of Procedure/Purpose if applying.
        """
        prompt = f"""
        Write a Statement of Purpose for applying to {university_name}.
        My Interests: {research_interests}
        """
        return await self.ai.generate_response(prompt, system_instruction="You are an admissions consultant.")

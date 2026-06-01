from src.core.ai_handler import AIHandler
from src.modules.professor_scout.processor.pdf_extractor import PDFExtractor
from src.core.tts.engine_interface import TTSEngine

class ContentProcessor:
    def __init__(self, ai_handler: AIHandler, tts_engine: TTSEngine):
        self.ai = ai_handler
        self.pdf_extractor = PDFExtractor()
        self.tts = tts_engine

    async def process_paper(self, pdf_path: str) -> dict:
        """
        Full pipeline for a single paper:
        1. Extract Text
        2. Summarize (English)
        3. Translate Summary (Persian)
        4. Generate Audio (En & Fa)
        """
        text = self.pdf_extractor.extract_text(pdf_path)
        if not text:
            return None
            
        # Limit text length for API context if necessary (simple truncation for now)
        truncated_text = text[:50000] 

        # Summarize
        prompt = self.ai.get_prompt("summarization", text=truncated_text)
        summary_en = await self.ai.generate_response(
            prompt=prompt,
            system_instruction="You are an expert research assistant."
        )
        
        # Translate
        summary_fa = await self.ai.generate_response(
            prompt=f"Translate this summary to Persian:\n\n{summary_en}",
            system_instruction="You are a professional translator."
        )
        
        # Generate Audio
        # audio_en_path = await self.tts.generate_audio(summary_en, pdf_path + "_en.mp3", "en")
        # audio_fa_path = await self.tts.generate_audio(summary_fa, pdf_path + "_fa.mp3", "fa")
        
        return {
            "summary_en": summary_en,
            "summary_fa": summary_fa,
            # "audio_en": audio_en_path,
            # "audio_fa": audio_fa_path
        }

    async def generate_summary(self, text: str, language: str = "English") -> str:
        """
        Generates a summary for a given text using the AI handler in the specified language.
        """
        # Get base prompt
        base_prompt = self.ai.get_prompt("summarization", text=text[:30000]) # Truncate for safety
        
        # Inject language instruction if not English
        if language.lower() != "english":
            prompt = f"{base_prompt}\n\nIMPORTANT: Write the entire summary in **{language}**."
        else:
            prompt = base_prompt

        summary = await self.ai.generate_response(
            prompt=prompt,
            system_instruction=f"You are an expert research assistant. Summarize the key findings in {language}."
        )
        return summary

    async def generate_professor_profile(self, papers_summaries: list) -> str:
        """
        Generates a 1-page summary of professor's research interests based on all paper summaries.
        """
        combined_summaries = "\n\n".join([p['summary_en'] for p in papers_summaries])
        
        profile = await self.ai.generate_response(
            prompt=f"Based on these paper summaries, write a one-page summary of the professor's research interests and key contributions:\n\n{combined_summaries}",
            system_instruction="You are an expert academic profiler."
        )
        return profile

import edge_tts
from src.core.tts.engine_interface import TTSEngine

class MicrosoftEdgeTTS(TTSEngine):
    async def generate_audio(self, text: str, output_path: str, language: str = "en") -> str:
        """
        Generates audio using Microsoft Edge TTS.
        """
        # Select voice based on language
        # Persian: fa-IR-FaridNeural or fa-IR-DilaraNeural
        # English: en-US-ChristopherNeural (or similar high quality)
        
        voice = "en-US-ChristopherNeural"
        if language == "fa":
            voice = "fa-IR-FaridNeural"
            
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(output_path)
        
        return output_path

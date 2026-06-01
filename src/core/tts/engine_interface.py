from abc import ABC, abstractmethod

class TTSEngine(ABC):
    @abstractmethod
    async def generate_audio(self, text: str, output_path: str, language: str = "en") -> str:
        """
        Generates audio from text and saves it to output_path.
        
        Args:
            text (str): The text to convert to speech.
            output_path (str): The file path to save the audio.
            language (str): 'en' for English, 'fa' for Persian.
            
        Returns:
            str: The path to the generated audio file.
        """
        pass

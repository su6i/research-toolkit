import os
import time
from typing import Optional
from src.core.config_loader import ConfigLoader
from src.core.web_utils import WebUtils

# Placeholder imports - these will need to be configured with actual clients
# from google import genai 
# import openai

class AIHandler:
    def __init__(self):
        self.api_key_gemini = os.getenv("GEMINI_API_KEY")
        self.api_key_openai = os.getenv("OPENAI_API_KEY") # Shared for DeepSeek if compatible
        
        # Initialize ConfigLoader to access prompts
        self.config = ConfigLoader()
        
        # Initialize clients here
        # self.gemini_client = ...
        # self.deepseek_client = ...

        # Track exhausted models to avoid futile retries during a session
        self._exhausted_models = set()
        
    def get_prompt(self, key: str, **kwargs) -> str:
        """
        Retrieves a prompt from config and formats it with kwargs.
        """
        prompts = self.config.get('prompts', {})
        prompt_template = prompts.get(key, "")
        if not prompt_template:
            print(f"Warning: Prompt key '{key}' not found in config.")
            return ""
            
        try:
            return prompt_template.format(**kwargs)
        except KeyError as e:
            print(f"Error formatting prompt '{key}': Missing argument {e}")
            return prompt_template

    async def generate_response(self, prompt: str, system_instruction: str = None) -> str:
        """
        Attempts to generate a response using the hierarchy:
        1. Gemini Flash 2.0
        2. Gemini Flash Lite
        3. DeepSeek
        4. Gemma 12B (Local/API)
        """
        
        # 1. Try Gemini Flash 2.0
        if "gemini-flash" not in self._exhausted_models:
            try:
                return await self._call_gemini_flash_2_0(prompt, system_instruction)
            except Exception as e:
                if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                    print("⚠️  Gemini Flash 2.0 quota reached. Marking as exhausted.")
                    self._exhausted_models.add("gemini-flash")
                else:
                    print(f"Gemini Flash 2.0 failed: {e}. Falling back...")
        
        # 2. Try Gemini Flash Lite
        if "gemini-flash-lite" not in self._exhausted_models:
            try:
                return await self._call_gemini_flash_lite(prompt, system_instruction)
            except Exception as e:
                if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                    print("⚠️  Gemini Flash Lite quota reached. Marking as exhausted.")
                    self._exhausted_models.add("gemini-flash-lite")
                else:
                    print(f"Gemini Flash Lite failed: {e}. Falling back...")
            
        # 3. Try DeepSeek (via OpenAI compatible API)
        if "deepseek" not in self._exhausted_models:
            try:
                return await self._call_deepseek(prompt, system_instruction)
            except Exception as e:
                if "429" in str(e) or "insufficient_quota" in str(e):
                    print("⚠️  DeepSeek quota reached. Marking as exhausted.")
                    self._exhausted_models.add("deepseek")
                else:
                    print(f"DeepSeek failed: {e}. Falling back...")
            
         # 4. Try Gemma 12B (Local/Fallback)
        try:
            return await self._call_gemma_12b(prompt, system_instruction)
        except Exception as e:
            print(f"All models failed. Last error: {e}")
            raise e

    async def _call_gemini_flash_2_0(self, prompt: str, system_instruction: str) -> str:
        from google import genai
        from google.genai import types
        
        client = genai.Client(api_key=self.api_key_gemini)
        response = client.models.generate_content(
            model="gemini-2.0-flash", # Stable identifier
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.1
            )
        )
        return response.text

    async def _call_gemini_flash_lite(self, prompt: str, system_instruction: str) -> str:
        from google import genai
        from google.genai import types
        
        client = genai.Client(api_key=self.api_key_gemini)
        response = client.models.generate_content(
            model="gemini-2.0-flash-lite", # Stable identifier
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.1
            )
        )
        return response.text

    async def _call_deepseek(self, prompt: str, system_instruction: str) -> str:
        from openai import OpenAI
        client = OpenAI(api_key=self.api_key_openai, base_url="https://api.deepseek.com")
        
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_instruction or "You are a helpful assistant."},
                {"role": "user", "content": prompt}
            ],
            stream=False
        )
        return response.choices[0].message.content
        
    async def _call_gemma_12b(self, prompt: str, system_instruction: str) -> str:
        # Fallback placeholder if no local provider is setup
        return "Gemma 12B Fallback: Local provider not configured."

    async def parse_professor_details(self, input_text: str) -> dict:
        """
        Uses AI to parse unstructured input text into a structured dictionary.
        Now detects URLs and fetches their content for richer extraction.
        """
        import json
        
        # 1. Extract URLs and fetch content
        urls = WebUtils.extract_urls(input_text)
        web_context = ""
        if urls:
            print(f"🌐 Found {len(urls)} links. Fetching content...")
            for url in urls:
                content = await WebUtils.fetch_page_text(url)
                if content:
                    web_context += f"\n--- Source: {url} ---\n{content[:3000]}\n" # Limit each page

        # 2. Prepare prompt
        prompt_key = "details_parsing"
        if not web_context:
            # Fallback to a simpler prompt if no web data was obtained
            web_context = "No supplementary web data could be retrieved. Please rely solely on the User Input provided."

        prompt = self.get_prompt(prompt_key, input_text=input_text, web_context=web_context)
        response = await self.generate_response(
            prompt, 
            system_instruction="You are a data extraction assistant. Output ONLY valid JSON. Do not include markdown backticks if possible."
        )
        
        if not response or not response.strip():
            print("Warning: AI returned an empty response for parsing.")
            return {}

        try:
            # Clean response more aggressively
            clean_response = response.strip()
            
            # Remove any markdown code block indicators
            if "```json" in clean_response:
                clean_response = clean_response.split("```json")[-1].split("```")[0]
            elif "```" in clean_response:
                clean_response = clean_response.split("```")[-1].split("```")[0]
            
            clean_response = clean_response.strip()
            
            return json.loads(clean_response)
        except Exception as e:
            print(f"Error parsing AI response to JSON: {e}")
            print(f"Raw response: {response}")
            return {}

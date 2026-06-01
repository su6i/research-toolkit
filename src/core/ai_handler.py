import asyncio
import os
from typing import Optional
from src.core.config_loader import ConfigLoader
from src.core.web_utils import WebUtils


class AIHandler:
    def __init__(self, preferred: Optional[str] = None):
        self.api_key_gemini = os.getenv("GEMINI_API_KEY")
        self.api_key_openai = os.getenv("OPENAI_API_KEY")
        self.config = ConfigLoader()
        self._exhausted_models: set = set()
        self._preferred = preferred  # e.g. "deepseek"

    def get_prompt(self, key: str, **kwargs) -> str:
        prompts = self.config.get("prompts", {})
        template = prompts.get(key, "")
        if not template:
            print(f"Warning: prompt key '{key}' not found in config.")
            return ""
        try:
            return template.format(**kwargs)
        except KeyError as e:
            print(f"Error formatting prompt '{key}': missing argument {e}")
            return template

    async def generate_response(self, prompt: str, system_instruction: str = "") -> str:
        """
        Waterfall: Gemini Flash 2.0 → Flash Lite → DeepSeek → Gemma fallback.
        All model calls are run via asyncio.to_thread() to avoid blocking the event loop.
        """
        _order = [
            ("gemini-flash",      self._call_gemini_flash_2_0),
            ("gemini-flash-lite", self._call_gemini_flash_lite),
            ("deepseek",          self._call_deepseek),
        ]
        if self._preferred:
            _order.sort(key=lambda x: 0 if x[0] == self._preferred else 1)
        for model_id, caller in _order:
            if model_id in self._exhausted_models:
                continue
            try:
                return await asyncio.to_thread(caller, prompt, system_instruction)
            except Exception as e:
                err = str(e)
                if "429" in err or "RESOURCE_EXHAUSTED" in err or "insufficient_quota" in err:
                    print(f"⚠️  {model_id} quota reached — marking exhausted.")
                    self._exhausted_models.add(model_id)
                else:
                    print(f"⚠️  {model_id} failed: {e} — falling back...")

        # Final fallback: Gemma 12B (local/placeholder)
        try:
            return await asyncio.to_thread(self._call_gemma_12b, prompt, system_instruction)
        except Exception as e:
            print(f"All models failed. Last error: {e}")
            raise

    # ── Model implementations (all synchronous — called via to_thread) ────────

    def _call_gemini_flash_2_0(self, prompt: str, system_instruction: str) -> str:
        from google import genai
        from google.genai import types
        from src.core import token_tracker
        client = genai.Client(api_key=self.api_key_gemini)
        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.1,
            ),
        )
        u = getattr(response, "usage_metadata", None)
        if u:
            token_tracker.record("gemini-flash",
                getattr(u, "prompt_token_count", 0) or 0,
                getattr(u, "candidates_token_count", 0) or 0)
        return response.text

    def _call_gemini_flash_lite(self, prompt: str, system_instruction: str) -> str:
        from google import genai
        from google.genai import types
        from src.core import token_tracker
        client = genai.Client(api_key=self.api_key_gemini)
        response = client.models.generate_content(
            model="gemini-2.0-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.1,
            ),
        )
        u = getattr(response, "usage_metadata", None)
        if u:
            token_tracker.record("gemini-flash-lite",
                getattr(u, "prompt_token_count", 0) or 0,
                getattr(u, "candidates_token_count", 0) or 0)
        return response.text

    def _call_deepseek(self, prompt: str, system_instruction: str) -> str:
        from openai import OpenAI
        from src.core import token_tracker
        base_url = os.getenv("OPENAI_API_BASE", "https://api.deepseek.com")
        client = OpenAI(api_key=self.api_key_openai, base_url=base_url)
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_instruction or "You are a helpful assistant."},
                {"role": "user",   "content": prompt},
            ],
            stream=False,
        )
        u = getattr(response, "usage", None)
        if u:
            token_tracker.record("deepseek",
                getattr(u, "prompt_tokens", 0) or 0,
                getattr(u, "completion_tokens", 0) or 0)
        return response.choices[0].message.content

    def _call_gemma_12b(self, prompt: str, system_instruction: str) -> str:
        # Override with a local Ollama/LMStudio endpoint by setting OLLAMA_BASE_URL
        ollama_url = os.getenv("OLLAMA_BASE_URL", "")
        if ollama_url:
            import requests
            payload = {
                "model": os.getenv("OLLAMA_MODEL", "gemma3:12b"),
                "prompt": f"{system_instruction}\n\n{prompt}" if system_instruction else prompt,
                "stream": False,
            }
            resp = requests.post(f"{ollama_url}/api/generate", json=payload, timeout=120)
            resp.raise_for_status()
            return resp.json().get("response", "")
        return "[Gemma fallback: set OLLAMA_BASE_URL to enable local model]"

    async def parse_professor_details(self, input_text: str) -> dict:
        import json

        urls = WebUtils.extract_urls(input_text)
        web_context = ""
        if urls:
            print(f"🌐 Found {len(urls)} links. Fetching content...")
            for url in urls:
                content = await WebUtils.fetch_page_text(url)
                if content:
                    web_context += f"\n--- Source: {url} ---\n{content[:3000]}\n"

        if not web_context:
            web_context = "No supplementary web data could be retrieved."

        prompt = self.get_prompt("details_parsing", input_text=input_text, web_context=web_context)
        response = await self.generate_response(
            prompt,
            system_instruction="You are a data extraction assistant. Output ONLY valid JSON.",
        )

        if not response or not response.strip():
            return {}

        try:
            clean = response.strip()
            if "```json" in clean:
                clean = clean.split("```json")[-1].split("```")[0]
            elif "```" in clean:
                clean = clean.split("```")[-1].split("```")[0]
            return json.loads(clean.strip())
        except Exception as e:
            print(f"Error parsing AI response: {e}\nRaw: {response[:200]}")
            return {}

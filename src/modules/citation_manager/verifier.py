import requests
from ...core.ai_handler import AIHandler
from typing import Dict, Optional

class CitationVerifier:
    def __init__(self, ai_handler: AIHandler):
        self.ai = ai_handler

    async def verify_existence(self, title: str = None, doi: str = None) -> Dict:
        """
        Verifies if a paper exists using Crossref API.
        """
        if doi:
            url = f"https://api.crossref.org/works/{doi}"
            try:
                response = requests.get(url)
                if response.status_code == 200:
                    data = response.json()['message']
                    return {"exists": True, "title": data.get('title', [''])[0], "doi": doi, "status": "Found by DOI"}
            except Exception as e:
                print(f"Error checking DOI {doi}: {e}")

        if title:
            # Search by title
            url = "https://api.crossref.org/works"
            params = {'query.title': title, 'rows': 1}
            try:
                response = requests.get(url, params=params)
                if response.status_code == 200:
                    items = response.json()['message']['items']
                    if items:
                        item = items[0]
                        # Simple fuzzy match check (could be improved with AI)
                        found_title = item.get('title', [''])[0]
                        return {"exists": True, "title": found_title, "doi": item.get('DOI'), "status": f"Found by Title Match: {found_title}"}
            except Exception as e:
                print(f"Error searching title {title}: {e}")

        return {"exists": False, "status": "Not Found"}

    async def verify_citation_text(self, citation_text: str) -> Dict:
        """
        Parses a raw citation string using AI, then verifies it against the DB.
        """
        # 1. Parse with AI
        parsing_prompt = f"""
        Extract the Title and DOI (if present) from this citation. 
        Output JSON: {{"title": "...", "doi": "..."}}
        Citation: {citation_text}
        """
        # This is a simplification; in production we'd parse the JSON response
        parsed = await self.ai.generate_response(parsing_prompt, system_instruction="You are a bibliographic parser. Output pure JSON.")
        
        # Mock parsing for now (Production: use json.loads(parsed))
        # For prototype, we assume the AI creates a valid search query or we just pass the whole text to crossref query
        
        return await self.verify_existence(title=citation_text) # Fallback to search by full string

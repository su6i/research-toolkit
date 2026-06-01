from src.core.ai_handler import AIHandler
from typing import List, Dict

class IdentityVerifier:
    def __init__(self, ai_handler: AIHandler):
        self.ai = ai_handler

    async def verify(self, professor_name: str, target_affiliations: List[str], 
                     found_profile_affiliation: str, recent_papers: List[str]) -> bool:
        """
        Verifies if a found profile belongs to the target professor using:
        1. Fuzzy affiliation matching (handled by AI or logic).
        2. Content-based verification using recent paper titles.
        
        Args:
            professor_name: Name of the professor.
            target_affiliations: List of known affiliations from config.
            found_profile_affiliation: Affiliation string from the scraped profile.
            recent_papers: List of titles of recent papers found on the profile.
            
        Returns:
            True if it's the correct person, False otherwise.
        """
        
        # 1. Direct/Fuzzy String Match (Fast Path)
        # If the found affiliation matches any of the targets closely, we might approve early.
        # But for "Professional" solution, we'll double check with AI if it's not an exact match.
        normalized_found = found_profile_affiliation.lower()
        for aff in target_affiliations:
            if aff.lower() in normalized_found or normalized_found in aff.lower():
                return True # High confidence match

        # 2. AI Verification (Deep Path)
        papers_text = "\n- ".join(recent_papers[:5]) # Top 5 papers
        affiliations_text = ", ".join(target_affiliations)
        
        prompt = self.ai.get_prompt("identity_verification", 
                                    name=professor_name, 
                                    affiliations=affiliations_text, 
                                    found_affiliation=found_profile_affiliation, 
                                    papers=papers_text)
        
        response = await self.ai.generate_response(prompt, system_instruction="You are an identity verification assistant. Output only TRUE or FALSE.")
        
        is_match = "TRUE" in response.upper().strip()
        print(f"AI Verification for {professor_name}: {'MATCH' if is_match else 'NO MATCH'} (Found: {found_profile_affiliation})")
        return is_match

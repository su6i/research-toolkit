import asyncio
import json
from src.core.ai_handler import AIHandler
from src.core.web_utils import WebUtils

class AutonomousScout:
    def __init__(self, ai_handler: AIHandler):
        self.ai = ai_handler
        self.visited_urls = set()
        self.max_depth = 2

    async def research_professor(self, initial_data: dict) -> dict:
        """
        Main recursive research loop.
        """
        professor_name = initial_data.get("name")
        if not professor_name:
            return initial_data
            
        print(f"🕵️  Autonomous Research started for: {professor_name}")
        
        # 1. Check for missing critical links (Scholar, ResearchGate, LinkedIn)
        missing_urls = self._identify_missing_sources(initial_data)
        
        if missing_urls:
            print(f"🔍 Searching for missing sources: {', '.join(missing_urls)}")
            discovered_links = await self._perform_discovery_search(professor_name, missing_urls)
            initial_data.update(discovered_links)

        # 2. Recursive multi-hop research
        current_profile = initial_data.copy()
        urls_to_visit = self._extract_urls_from_dict(current_profile)
        
        for url in urls_to_visit:
            await self._crawl_recursive(url, professor_name, current_profile, depth=0)
            
        return current_profile

    def _identify_missing_sources(self, data: dict) -> list:
        sources = ["researchgate", "google scholar", "linkedin", "github"]
        missing = []
        for s in sources:
            if not data.get(s):
                missing.append(s)
        return missing

    async def _perform_discovery_search(self, name: str, sources: list) -> dict:
        discovered = {}
        for source in sources:
            query = f"{name} {source} profile"
            results = WebUtils.search(query, max_results=3)
            # Use AI to pick the best link
            best_link = await self._pick_best_link(name, source, results)
            if best_link:
                discovered[source.replace(" ", "")] = best_link
        return discovered

    async def _pick_best_link(self, name: str, source: str, results: list) -> str:
        if not results: return None
        
        links_str = "\n".join([f"- {r['title']}: {r['href']}" for r in results])
        prompt = f"Identify the official {source} profile for {name} from these links:\n{links_str}\nOutput ONLY the URL. If none match, output 'None'."
        
        response = await self.ai.generate_response(prompt)
        url = response.strip()
        return url if url.startswith("http") else None

    async def _crawl_recursive(self, url: str, name: str, profile: dict, depth: int):
        if depth >= self.max_depth or url in self.visited_urls:
            return
        
        self.visited_urls.add(url)
        print(f"🌐 [{depth}] Visiting: {url}")
        
        # Extract page text for enrichment
        content = await WebUtils.fetch_page_text(url)
        if content:
            # AI enrichment: Extract any new info from this page
            new_info = await self.ai.parse_professor_details(content)
            self._merge_profiles(profile, new_info)
            
        # Extract internal/external links for further discovery
        links = await WebUtils.extract_all_links(url)
        if not links: return

        # AI Prioritization: Which links are worth following?
        links_json = json.dumps(links[:15]) # Limit to top 15 for AI
        prompt = self.ai.get_prompt("link_prioritization", name=name, links_json=links_json)
        
        response = await self.ai.generate_response(prompt)
        try:
            # Simple list extraction from response
            import re
            top_urls = re.findall(r'https?://(?:[-\w.]|(?:%[\da-fA-F]{2}))+', response)
            
            for next_url in top_urls:
                await self._crawl_recursive(next_url, name, profile, depth + 1)
        except:
            pass

    def _extract_urls_from_dict(self, data: dict) -> list:
        urls = []
        for v in data.values():
            if isinstance(v, str) and v.startswith("http"):
                urls.append(v)
            elif isinstance(v, list):
                for item in v:
                    if isinstance(item, str) and item.startswith("http"):
                        urls.append(item)
        return list(set(urls))

    def _merge_profiles(self, base: dict, new: dict):
        for k, v in new.items():
            if not v: continue
            if k not in base or not base[k]:
                base[k] = v
            elif k == "affiliations" and isinstance(v, list):
                base[k] = list(set(base[k] + v))
            elif isinstance(v, list) and isinstance(base[k], list):
                 base[k] = list(set(base[k] + v))

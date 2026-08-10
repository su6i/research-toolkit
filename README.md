# research-toolkit

A research automation CLI with two core modules: **professor discovery** for PhD applications, and **cross-platform idea synthesis** for tracking trends and generating startup/research ideas.

---

## Modules

### 1. Professor Scout

Find and research potential PhD supervisors — without knowing their names in advance.

**Web UI** — Interactive search and analysis:
```bash
uv run python main.py serve
```
- FastAPI + Jinja2 interface available at `http://localhost:8766`
- Real-time token counter & cost tracking in the navigation bar
- Seamless integration between Discover and Research flows


**Discover** — keyword-based author search across academic databases:
```bash
uv run python main.py discover \
  --keywords "multi-agent reinforcement learning portfolio" \
  --sources arxiv dblp semantic_scholar openalex springer \
  --since-year 2022 \
  --top 10 \
  --format md          # txt (default) | md | xlsx
```
- Searches ArXiv, DBLP, Semantic Scholar, OpenAlex, and Springer simultaneously (async, rate-limited)
- Extracts author names + affiliations from matching papers
- Merges and deduplicates across sources using SQLite FTS5 paper index
- Ranking toggle: supports BM25, Semantic, or LLM-based scoring against your profile
- Saves ranked output to CWD automatically

**Research** — deep profile of a specific professor:
```bash
uv run python main.py research \
  --professor "Vianney Perchet" \
  --institution "CREST / ENSAE Paris" \
  --email "perchet@ensae.fr" \
  --gender M \
  --lang fr \
  --story "During my internship I observed that standard MARL agents degrade under regime switches..."
```
- Fetches publications from DBLP + ArXiv (+ web search fallback for non-CS professors)
- LLM analyzes overlap between professor's papers and your research direction
- Identifies the specific open question in each cited paper
- Generates a targeted cold email (fr or en) with gap-first structure
- Validates output: forbidden phrases, word count, signature, year citation
- Optionally updates `tracking.json` for application tracking

**Email rules enforced:**
- Opens with the research gap, never with "I am writing to express…"
- Cites ≥1 paper with exact title + venue + year
- 200–260 words
- Forbidden: "your work inspired me", "je suis passionné", stacking statistics

---

### 2. Idea Generator

Multi-source idea discovery with a multi-agent RAG pipeline.

**Collect + synthesize ideas across 6 platforms:**
```bash
uv run python main.py idea \
  --keywords "AI agents automation" \
  --sources github youtube arxiv reddit producthunt \
  --count 10
```

**Search collected data:**
```bash
uv run python main.py query "reinforcement learning" --source github --metric stars --limit 20
uv run python main.py query "devops" --semantic          # vector search
uv run python main.py query --trending --source youtube --region FR
```

**Pipeline internals (Agentic RAG):**
1. **PLAN** — LLM expands your query into per-platform search terms
2. **RETRIEVE** — all connectors run in parallel (GitHub, YouTube, arXiv, Reddit, ProductHunt, IndieHackers)
3. **REFLECT** — LLM scores coverage 1–10
4. **RETRY** — if coverage < 6, broadens query and retries (max 2 rounds)
5. **SYNTHESIZE** — generates structured ideas with problem/solution/effort/uniqueness

Data stored in SQLite (keyword search) + ChromaDB (semantic/vector search).

---

### 3. Citation Verifier

```bash
uv run python main.py citation --verify "Dupont, J. (2023). MARL for Execution. NeurIPS."
```
- Queries CrossRef + Semantic Scholar
- Returns: valid/invalid, confidence score, canonical title, DOI, corrected citation suggestion

---

### 4. Clipping Service

Local FastAPI server for saving articles/pages during research sessions:
```bash
uv run python main.py clipper --start-server   # http://127.0.0.1:8000
uv run python main.py clipper --set-project "phd-application-2026"
```

---

## Architecture

```
src/
├── core/
│   ├── ai_handler.py     ← LLM waterfall: Gemini 2.0 Flash → Flash Lite → DeepSeek → Gemma/Ollama
│   ├── http_client.py    ← Async HTTP (aiohttp) + rate limiting + retry + disk cache
│   ├── cache.py          ← Disk cache with per-host TTL (ArXiv 6h, DBLP 24h, CrossRef 72h)
│   ├── db_manager.py     ← SQLite with thread-local connection pool + schema migrations
│   └── logger.py         ← Structured logging, level via RESEARCH_TOOLKIT_LOG_LEVEL
│
└── modules/
    ├── professor_scout/
    │   ├── discover_pipeline.py      ← keyword → ranked author list
    │   ├── research_pipeline.py      ← professor → papers → gap analysis → email
    │   ├── scraper/                  ← ArXiv, DBLP, ResearchGate, web search fallback
    │   ├── discovery/                ← arxiv_author_finder, dblp_author_finder, profile_builder
    │   ├── analyzer/overlap_analyzer.py  ← LLM gap analysis (key_finding + open_question + why_relevant)
    │   └── generator/email_writer.py     ← gap-first email, forbidden phrases validation
    │
    └── idea_generator/
        ├── synthesizer.py            ← public API: collect() + run()
        ├── agents/                   ← OrchestratorAgent (plan→retrieve→reflect→retry→synthesize)
        ├── connectors/               ← YouTube, GitHub, arXiv, Reddit, ProductHunt, IndieHackers
        └── storage/                  ← IdeaDatabase (SQLite) + VectorStore (ChromaDB)
```

---

## Installation

**Requirements:** Python 3.10+, [uv](https://github.com/astral-sh/uv)

```bash
git clone https://github.com/su6i/research-toolkit
cd research-toolkit
bash install.sh
cp .env.example .env
# fill in API keys
```

---

## API Keys

| Variable | Source | Required for |
|----------|--------|-------------|
| `GEMINI_API_KEY` | [aistudio.google.com](https://aistudio.google.com/app/apikey) | All LLM features (primary) |
| `DEEPSEEK_API_KEY` | [platform.deepseek.com](https://platform.deepseek.com/api_keys) | LLM fallback |
| `YOUTUBE_API_KEY` | [console.cloud.google.com](https://console.cloud.google.com) → YouTube Data API v3 | `query --source youtube` |
| `GITHUB_TOKEN` | [github.com/settings/tokens](https://github.com/settings/tokens) | `query --source github` |
| `REDDIT_CLIENT_ID/SECRET` | [reddit.com/prefs/apps](https://reddit.com/prefs/apps) | `query --source reddit` |

**Candidate identity** (for email generation):
```env
CANDIDATE_NAME=Your Full Name
CANDIDATE_EMAIL=your@email.com
CANDIDATE_LINKEDIN=linkedin.com/in/yourprofile
CANDIDATE_DEGREE=Master in Computer Science
CANDIDATE_UNIVERSITY=University Name
CANDIDATE_LOCATION=City, Country
CANDIDATE_PROFILE_PATH=~/path/to/search_profile.md
```

Optional local model: set `OLLAMA_BASE_URL=http://localhost:11434` to use Gemma/Llama as final LLM fallback.

---

## Tests

```bash
uv run pytest tests/ -v   # 26 tests
```

---

## License

MIT — see [LICENSE](LICENSE)

# Research Toolkit — Developer Reference

## Setup

First run auto-installs all dependencies via `uv`:
```bash
uv run python main.py
```

Manual install:
```bash
bash install.sh
```

API keys go in `.env` (copy from `.env.example` if needed):
```
GEMINI_API_KEY=
GITHUB_TOKEN=
YOUTUBE_API_KEY=
REDDIT_CLIENT_ID=
REDDIT_CLIENT_SECRET=
PRODUCTHUNT_API_TOKEN=
```

See `docs/api-keys/` for step-by-step guides for each key.

---

## Commands

### `idea` — Collect data + generate ideas

```bash
# Full pipeline: scrape all sources, then generate 10 ideas
uv run python main.py idea --keywords "devops automation"

# Limit to specific sources
uv run python main.py idea --keywords "seawater farming" --sources arxiv github reddit

# Generate more ideas
uv run python main.py idea --keywords "LLM agents" --count 20

# Trending mode (platform trending instead of search)
uv run python main.py idea --keywords "AI" --mode trending
```

### `query` — Search the collected database

```bash
# Top 10 YouTube videos about devops sorted by likes
uv run python main.py query "devops" --source youtube --metric likes --limit 10

# Top GitHub repos about LLMs sorted by stars
uv run python main.py query "LLM" --source github --metric stars --limit 10

# Top academic papers sorted by publication date
uv run python main.py query "seawater agriculture" --source arxiv --metric published_at

# Semantic search (multilingual — works in any language, even Persian)
uv run python main.py query "seawater farming" --semantic

# All sources, sorted by views
uv run python main.py query "claude code" --metric views --limit 20

# --- Language & Region filters (YouTube only) ---

# Persian-language videos only
uv run python main.py query "music" --source youtube --lang fa

# German-language AI content
uv run python main.py query "artificial intelligence" --source youtube --lang de

# Any language, but from Iran's regional YouTube chart
uv run python main.py query "cooking" --source youtube --region IR

# --- Trending mode (no keyword required) ---

# Global trending — most-viewed YouTube videos right now
uv run python main.py query --source youtube --trending

# Trending in Iran
uv run python main.py query --source youtube --trending --region IR

# Trending in Germany, top 20
uv run python main.py query --source youtube --trending --region DE --limit 20

# Trending sorted by likes instead of views
uv run python main.py query --source youtube --trending --metric likes --limit 5
```

**All `--metric` values:**

| Value | Description |
|-------|-------------|
| `views` | Total view count (default) |
| `likes` | Total likes / upvotes |
| `stars` | GitHub stars |
| `citations` | Academic citation count |
| `comments` | Number of comments |
| `published_at` | Publication date, newest first |

**All `--source` values:** `github` `youtube` `arxiv` `reddit` `producthunt` `indiehackers`

**Language codes (`--lang`, YouTube only):** `fa` `en` `de` `ar` `zh` `es` `fr` `ru` `ja` `ko` `tr` `pt` `hi`

**Region codes (`--region`, YouTube only):** `IR` `US` `GB` `DE` `FR` `JP` `KR` `AU` `CA` `IN` `TR` `SA` `AE` `BR`

> **Note on coverage:** Results are limited to what the API returns per query (max 50 per request). They are not exhaustive across all of YouTube or GitHub. Run with broader keywords to increase coverage.

### `list` — Database summary

```bash
uv run python main.py list
uv run python main.py list --details
```

### `scout` — Find and analyze professors

```bash
uv run python main.py scout
uv run python main.py scout --professor "Geoffrey Hinton"
```

### `clipper` — Desktop clipping service

```bash
uv run python main.py clipper --start-server
uv run python main.py clipper --set-project my-research
```

---

## Implemented Sources

| Source | API | Auth Required | Quota | Notes |
|--------|-----|---------------|-------|-------|
| **YouTube** | Data API v3 | `YOUTUBE_API_KEY` | 10,000 units/day free | Views, likes, comments, lang/region filter |
| **GitHub** | REST API v3 | `GITHUB_TOKEN` (optional) | 60 req/hr unauthenticated, 5,000 authenticated | Search repos by stars |
| **arXiv** | XML API | None | Unlimited | Academic papers, citations |
| **Reddit** | OAuth API | `REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET` | ~60 req/min | Post score, comments |
| **ProductHunt** | GraphQL API | `PRODUCTHUNT_API_TOKEN` | Generous free tier | Votes, comments |
| **Indie Hackers** | Playwright scrape | None | Rate-limit yourself | Upvotes |

> **TikTok:** No free public API exists. TikTok trends are covered indirectly via YouTube Shorts and Reddit.

---

## Architecture

```
src/modules/idea_generator/
├── connectors/              # One file per source — add new sources here
│   ├── base.py              # SourceItem dataclass + BaseConnector ABC
│   ├── __init__.py          # REGISTRY dict — maps name → connector class
│   ├── github.py
│   ├── youtube.py           # search(query, lang, region) + get_trending(region)
│   ├── arxiv.py
│   ├── reddit.py
│   ├── producthunt.py
│   └── indiehackers.py
├── storage/
│   ├── idea_db.py           # SQLite — metadata, filtering, sort by metric
│   └── vector_store.py      # ChromaDB + BM25 + RRF + cross-encoder reranker
├── agents/
│   ├── retriever_agent.py   # Per-source hybrid search + AI analysis
│   ├── synthesis_agent.py   # Cross-source idea generation
│   └── orchestrator.py      # plan → retrieve → reflect → retry → synthesize
└── synthesizer.py           # Public API: collect, run, query_top, semantic_search
```

### Search pipeline (hybrid RAG)

```
query
  │
  ├─ Dense search  (ChromaDB cosine similarity — semantic)
  ├─ Sparse search (BM25 keyword matching — exact terms)
  ├─ RRF fusion    (Reciprocal Rank Fusion — merges both ranked lists)
  └─ Reranker      (cross-encoder ms-marco-MiniLM-L-6-v2 — final scoring)
```

Multilingual: `paraphrase-multilingual-MiniLM-L12-v2` maps queries in any language to the same vector space — a Persian query finds English papers and vice versa.

### SourceItem fields

| Field | Type | Description |
|-------|------|-------------|
| `source` | str | Connector name (youtube, github, ...) |
| `source_id` | str | Platform-native ID |
| `title` | str | Title / name |
| `url` | str | Direct link |
| `description` | str | Summary or body text |
| `author` | str | Channel / username / author |
| `tags` | List[str] | Labels, topics |
| `views` | int | View count |
| `likes` | int | Like / upvote count |
| `stars` | int | GitHub stars |
| `forks` | int | GitHub forks |
| `citations` | int | Academic citations |
| `comments` | int | Comment count |
| `published_at` | datetime | Publication date |
| `search_query` | str | Query that produced this item |
| `full_text` | str | Full body text (optional) |
| `thumbnail_url` | str | Thumbnail image URL |

### Adding a new source

1. Create `connectors/mysource.py` — subclass `BaseConnector`, implement `search(query, max_results)`
2. Add one line to `connectors/__init__.py`:
   ```python
   "mysource": MySourceConnector
   ```

That's it. The connector is automatically picked up by the orchestrator, the CLI, and the amir-cli `trend` command.

---

## Integration with amir-cli

The `amir trend` command in the `amir-cli` project bridges directly to this toolkit:

```bash
amir trend                           # YouTube global trending (no keyword)
amir trend "AI tools"                # Search YouTube
amir trend "موزیک" --lang fa         # Persian videos
amir trend --region IR               # Trending in Iran
amir trend "LLM" --source github --metric stars
amir trend "devops" --ideas          # Generate ideas
```

The bridge calls `.venv/bin/python main.py query [args]` directly from this directory.
To use a custom path: `export RESEARCH_TOOLKIT_DIR=/path/to/research_toolkit`

---

## Package Management

Always use `uv`, never `pip` directly:
```bash
uv add <package>                          # add new dependency
uv pip install -r requirements.txt        # install all from requirements.txt
uv run python main.py                     # run with managed venv
```

## قوانین Agent

### قوانین مشترک (از agent-constitution)
تمام فایل‌های `.agent/constitution/rules/` را بخوان و رعایت کن.
آپدیت: `git submodule update --remote .agent/constitution`

### قوانین اختصاصی این پروژه
تمام فایل‌های `.agent/local-rules/` را بخوان.
در صورت تناقض، **قوانین اختصاصی (local-rules) اولویت دارند.**


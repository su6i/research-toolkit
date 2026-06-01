# research-toolkit

A multi-purpose research CLI for academic workflows: discover PhD supervisors by topic, analyze professor publications, generate targeted cold emails, and collect cross-platform idea signals.

## Features

| Command | Description |
|---------|-------------|
| `research discover` | Find potential supervisors by topic keywords (ArXiv + DBLP) |
| `research professor` | Deep-research a professor: papers → gap analysis → email |
| `idea` | Collect and synthesize ideas from GitHub, YouTube, arXiv, Reddit, ProductHunt |
| `query` | Search collected data with keyword or semantic (vector) search |
| `clipper` | Local clipping server — save articles/pages for later analysis |
| `list` | Show collected professor/paper database summary |

## Installation

**Requirements:** Python 3.10+, [uv](https://github.com/astral-sh/uv)

```bash
git clone https://github.com/your-username/research-toolkit
cd research-toolkit
bash install.sh
```

Copy and fill in your API keys:

```bash
cp .env.example .env
# Edit .env with your keys
```

## Quick Start

### Discover PhD supervisors by topic

```bash
uv run python main.py discover \
  --keywords "multi-agent reinforcement learning portfolio" \
  --sources arxiv dblp \
  --since-year 2022 \
  --top 10

# Output saved to: ./discover_multi-agent_YYYYMMDD.txt
# Other formats: --format md | --format xlsx
```

### Research a specific professor

```bash
uv run python main.py research \
  --professor "Vianney Perchet" \
  --institution "CREST / ENSAE Paris" \
  --email "perchet@ensae.fr" \
  --gender M \
  --lang fr \
  --story "My experience with MARL in financial microstructure..."
```

### Idea discovery across platforms

```bash
uv run python main.py idea --keywords "AI agents automation" --count 10
uv run python main.py query "reinforcement learning" --source github --metric stars
uv run python main.py query --trending --source youtube --region US
```

## API Keys

| Variable | Source | Required for |
|----------|--------|-------------|
| `GEMINI_API_KEY` | [aistudio.google.com](https://aistudio.google.com/app/apikey) | LLM (primary) |
| `DEEPSEEK_API_KEY` | [platform.deepseek.com](https://platform.deepseek.com/api_keys) | LLM (fallback) |
| `YOUTUBE_API_KEY` | [console.cloud.google.com](https://console.cloud.google.com) → YouTube Data API v3 | `query --source youtube` |
| `GITHUB_TOKEN` | [github.com/settings/tokens](https://github.com/settings/tokens) | `query --source github` |
| `REDDIT_CLIENT_ID/SECRET` | [reddit.com/prefs/apps](https://reddit.com/prefs/apps) | `query --source reddit` |

See `.env.example` for the full list.

## Candidate Identity

For email generation, set these in `.env`:

```env
CANDIDATE_NAME=Your Full Name
CANDIDATE_EMAIL=your@email.com
CANDIDATE_LINKEDIN=linkedin.com/in/yourprofile
CANDIDATE_DEGREE=Master in Computer Science
CANDIDATE_UNIVERSITY=University Name
CANDIDATE_LOCATION=City, Country
CANDIDATE_PROFILE_PATH=~/path/to/search_profile.md
```

## Output Formats (discover)

| Flag | Output |
|------|--------|
| `--format txt` | Plain text (default) — saved to CWD |
| `--format md` | Markdown — suitable for `amir pdf` rendering |
| `--format xlsx` | Excel spreadsheet |
| `--save PATH` | Override output path |

## Architecture

```
src/
├── core/
│   ├── ai_handler.py       ← LLM waterfall: Gemini → DeepSeek → Gemma
│   ├── http_client.py      ← Async HTTP with rate limiting + retry
│   ├── db_manager.py       ← SQLite persistence
│   └── config_loader.py    ← YAML config + .env loading
└── modules/
    ├── professor_scout/
    │   ├── discover_pipeline.py   ← keyword → author discovery
    │   ├── research_pipeline.py   ← professor → papers → email
    │   ├── scraper/               ← ArXiv, DBLP, ResearchGate, web
    │   ├── discovery/             ← author finding by topic
    │   ├── analyzer/              ← LLM overlap analysis
    │   └── generator/             ← email writer
    └── idea_generator/
        ├── synthesizer.py         ← orchestrator
        └── connectors/            ← YouTube, GitHub, arXiv, Reddit, ...
```

## Local Model (Optional)

Set `OLLAMA_BASE_URL=http://localhost:11434` to use a local Ollama model as final fallback instead of the built-in placeholder.

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=gemma3:12b
```

## License

MIT — see [LICENSE](LICENSE)

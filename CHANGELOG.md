# Changelog

## [Unreleased] - 2026-08-10
### Added
- **Web UI**: FastAPI+Jinja2 Web UI running on localhost:8766.
- **Index**: SQLite FTS5 paper index to eliminate mandatory LLM calls for discovery and research.
- **Sources**: Added OpenAlex, Semantic Scholar, and Springer sources.
- **Ranking**: BM25 / Semantic / LLM ranking toggle in Discover.
- **Tracking**: Token counter and real-time cost tracking in the Web UI navbar.

### Fixed
- **Submodule**: Repinned `.agent/constitution` submodule to current HEAD.
- **Docs**: Fixed port docstring/default mismatch in `main.py` to accurately reflect port 8766.

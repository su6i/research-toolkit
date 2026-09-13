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
- **VectorStore**: Pinned `chromadb>=0.6,<0.7` (was the open range `>=0.4.0,<1`, which let
  chromadb silently upgrade past a breaking collection-config format change). Collections
  created on chromadb <0.6 store `config_json_str = '{}'`, which chromadb 0.6's migration
  path fails to read (`KeyError: '_type'`), crashing every command that touches the store
  (e.g. `amir trend`). `VectorStore` now catches this and self-repairs the collection's
  config row in place -- backing up the sqlite file first, reading the collection's real
  HNSW distance metric from `collection_metadata` (never assuming cosine), and retrying
  once -- instead of requiring a manual sqlite edit.
- **VectorStore**: Silenced the harmless-but-noisy `Failed to send telemetry event
  ClientStartEvent: capture() takes 1 positional argument but 3 were given` line that
  prefixed every run (a chromadb/posthog version-skew bug); telemetry is also now
  explicitly disabled via `Settings(anonymized_telemetry=False)`.

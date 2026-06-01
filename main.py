import os
import sys

# Must be set before any ML library imports to suppress progress bars/warnings
os.environ.setdefault("TQDM_DISABLE", "1")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")

import argparse
import asyncio
import subprocess
import time

# --- BOOTSTRAP: Auto-install dependencies if missing ---
def bootstrap():
    """
    Checks for critical dependencies. If missing, runs install.sh and restarts
    the script using the virtual environment.
    """
    try:
        import questionary
        import yaml
        from dotenv import load_dotenv
        import argcomplete
        import chromadb
        import rank_bm25
        import sentence_transformers
        import aiohttp
    except ImportError:
        # Only print if we are actually missing something
        print("🚀 Initializing research environment...")
        
        installer_path = os.path.join(os.path.dirname(__file__), "install.sh")
        if not os.path.exists(installer_path):
            print("❌ install.sh not found. Please run 'pip install -r requirements.txt' manually.")
            sys.exit(1)
            
        try:
            # Make executable
            subprocess.run(["chmod", "+x", installer_path], check=True, capture_output=True)
            # Run installer - let's make it more quiet
            subprocess.run(["bash", installer_path], check=True)
        except subprocess.CalledProcessError:
            print("❌ Installation failed.")
            sys.exit(1)
        
        # Determining python interpreter in venv... (unchanged)
        
        # Determine the python interpreter in the venv
        venv_python = os.path.join(os.path.dirname(__file__), ".venv", "bin", "python")
        if not os.path.exists(venv_python):
             # Fallback for Windows or different venv name if uv changed it, generally .venv/bin/python
             venv_python = sys.executable 
        
        # Re-execute the script with the parsed arguments
        os.execv(venv_python, [venv_python] + sys.argv)

# Run bootstrap check before other imports
bootstrap()

# --- Normal Imports ---
try:
    import argcomplete
except ImportError:
    argcomplete = None

import questionary 
from prompt_toolkit import prompt as prompt_sync # Rename for clarity
from prompt_toolkit import PromptSession # Better for async usage
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.formatted_text import HTML
from src.core.ai_handler import AIHandler
from src.core.tts.edge_tts_engine import MicrosoftEdgeTTS
from src.core.db_manager import DatabaseManager
from src.core.auth_manager import AuthManager
from src.core.config_loader import ConfigLoader
from src.core.web_utils import WebUtils

# Module Imports
from src.modules.professor_scout.processor.content_processor import ContentProcessor
from src.modules.professor_scout.processor.identity_verifier import IdentityVerifier
from src.modules.professor_scout.scraper.downloader import PDFDownloader
from src.modules.idea_generator.brainstorm import Brainstormer
from src.modules.clipping_service import server as clip_server
from src.modules.clipping_service.storage import ClipStorage
from src.modules.professor_scout.scraper.researchgate_scraper import ResearchGateScraper
from src.modules.professor_scout.orchestrator import AutonomousScout

async def main():
    config = ConfigLoader()
    
    # CLI Setup
    parser = argparse.ArgumentParser(description="Research Toolkit CLI")
    subparsers = parser.add_subparsers(dest="command", help="Available modules")
    
    # 1. SCOUT
    scout_parser = subparsers.add_parser("scout", help="Find and analyze professors")
    scout_parser.add_argument("--professor", type=str, help="Professor name")

    # 1b. RESEARCH — professor research pipeline (publications → overlap → email)
    research_parser = subparsers.add_parser(
        "research",
        help="Research a professor: fetch papers, analyze overlap, generate email"
    )
    research_parser.add_argument("--professor", required=True, help="Professor full name")
    research_parser.add_argument("--institution", default="", help="Institution / lab name")
    research_parser.add_argument("--email", default="", help="Professor email address")
    research_parser.add_argument("--gender", choices=["M", "F"], default="M",
                                 help="Gender for salutation (M=Monsieur, F=Madame)")
    research_parser.add_argument("--context", default="",
                                 help="Programme / context (e.g. 'MAQi programme')")
    research_parser.add_argument("--profile", default="",
                                 help="Path to candidate profile markdown file")
    research_parser.add_argument("--lang", choices=["fr", "en"], default="fr",
                                 help="Email language (default: fr)")
    research_parser.add_argument("--since-year", type=int, default=2021,
                                 help="Fetch papers since this year (default: 2021)")
    research_parser.add_argument("--tracking", default="",
                                 help="Path to tracking.json to update with supervisor data")
    research_parser.add_argument("--position-id", default="",
                                 help="Position ID in tracking.json to update")
    research_parser.add_argument("--scholar-url", default="",
                                 help="Google Scholar or personal page URL (fallback for non-CS professors)")
    research_parser.add_argument("--story", default="",
                                 help="Candidate's genuine narrative/motivation (overrides profile for email tone)")
    
    # 1c. DISCOVER — find potential supervisors by topic keywords
    discover_parser = subparsers.add_parser(
        "discover",
        help="Discover potential PhD supervisors by topic keywords (ArXiv + DBLP)"
    )
    discover_parser.add_argument("--keywords", nargs="+", required=True,
                                 help="Topic keywords (e.g. MARL portfolio optimization sentiment)")
    discover_parser.add_argument("--sources", nargs="+",
                                 choices=["arxiv", "dblp", "semantic_scholar"],
                                 default=["arxiv", "dblp"],
                                 help="Sources to search (default: arxiv dblp). Add semantic_scholar for finance/economics")
    discover_parser.add_argument("--since-year", type=int, default=2022,
                                 help="Include papers since this year (default: 2022)")
    discover_parser.add_argument("--min-papers", type=int, default=2,
                                 help="Minimum topic-relevant papers per author (default: 2)")
    discover_parser.add_argument("--top", type=int, default=10,
                                 help="Number of top candidates to show (default: 10)")
    discover_parser.add_argument("--profile", default="",
                                 help="Path to candidate profile markdown (enables LLM scoring)")
    discover_parser.add_argument("--categories", nargs="+",
                                 help="ArXiv category filter (e.g. cs.LG q-fin.CP)")
    discover_parser.add_argument("--format", choices=["txt", "md", "xlsx"],
                                 default="txt",
                                 help="Output format (default: txt). md=Markdown, xlsx=Excel")
    discover_parser.add_argument("--save", default="",
                                 help="Override output file path (default: discover_KEYWORD_DATE.txt in CWD)")
    # Integration with research pipeline
    discover_parser.add_argument("--pick", type=int, default=0, metavar="N",
                                 help="After discover, immediately run research on candidate N")
    discover_parser.add_argument("--pick-gender", choices=["M", "F"], default="M",
                                 help="Gender for picked candidate salutation (default: M)")
    discover_parser.add_argument("--pick-lang", choices=["fr", "en"], default="fr",
                                 help="Email language for picked candidate (default: fr)")
    discover_parser.add_argument("--pick-story", default="",
                                 help="Candidate story/motivation for picked candidate email")
    discover_parser.add_argument("--pick-email", default="",
                                 help="Professor email for picked candidate")
    # Export to apply tracker
    discover_parser.add_argument("--tracking", default="",
                                 help="Export top candidates to this tracking.json path")
    discover_parser.add_argument("--position-id", default="",
                                 help="Position ID key inside tracking.json")

    # 2. IDEA
    idea_parser = subparsers.add_parser("idea", help="Generate ideas from GitHub/YouTube/arXiv/Reddit/ProductHunt/IndieHackers")
    idea_parser.add_argument("--keywords", nargs="+", help="Keywords to search across all sources")
    idea_parser.add_argument("--sources", nargs="+",
                             choices=["github", "youtube", "arxiv", "reddit", "producthunt", "indiehackers"],
                             help="Limit to specific sources (default: all)")
    idea_parser.add_argument("--count", type=int, default=10, help="Number of ideas to generate")
    idea_parser.add_argument("--mode", choices=["search", "trending"], default="search",
                             help="search = query-based | trending = platform trending")
    idea_parser.add_argument("--top", type=int, default=8, help="Top N items per source fed to AI")
    
    # 3. CLIPPER
    clipper_parser = subparsers.add_parser("clipper", help="Desktop clipping service")
    clipper_parser.add_argument("--start-server", action="store_true", help="Start the local clipping server")
    clipper_parser.add_argument("--set-project", type=str, help="Set the active research project")
    
    # 4. CITATION
    citation_parser = subparsers.add_parser("citation", help="Manage citations")
    citation_parser.add_argument("--verify", type=str, help="Verify a citation string")
    
    # 5. QUERY  (search the collected idea database)
    query_parser = subparsers.add_parser("query", help="Search collected ideas database")
    query_parser.add_argument("term", nargs="?", help="Search term (semantic or keyword)")
    query_parser.add_argument("--source", choices=["github", "youtube", "arxiv", "reddit", "producthunt", "indiehackers"],
                              help="Limit to one source")
    query_parser.add_argument("--metric", choices=["views", "likes", "stars", "citations", "comments", "published_at"],
                              default="views", help="Sort metric (default: views)")
    query_parser.add_argument("--limit", type=int, default=10, help="Number of results")
    query_parser.add_argument("--semantic", action="store_true",
                              help="Use semantic (vector) search instead of keyword search")
    query_parser.add_argument("--lang", type=str, metavar="CODE",
                              help="Language filter for YouTube (e.g. fa, en, de, ar)")
    query_parser.add_argument("--region", type=str, metavar="CODE",
                              help="Region filter for YouTube trending (e.g. IR, US, GB)")
    query_parser.add_argument("--trending", action="store_true",
                              help="Fetch platform trending instead of searching by term")

    # 6. BATCH — run research on multiple professors from YAML
    batch_parser = subparsers.add_parser(
        "batch",
        help="Run research pipeline on a list of professors from a YAML file"
    )
    batch_parser.add_argument("yaml_file", help="Path to batch YAML file (see docs for format)")
    batch_parser.add_argument("--concurrency", type=int, default=3,
                              help="Max parallel research runs (default: 3)")
    batch_parser.add_argument("--output-dir", default="output",
                              help="Directory for email drafts (default: output/)")
    batch_parser.add_argument("--save", default="",
                              help="Override path for comparison table (default: batch_results_DATE.md)")

    # 7. RG-LOGIN — interactive ResearchGate login to persist session
    rg_login_parser = subparsers.add_parser(
        "rg-login",
        help="Open browser to log in to ResearchGate (saves session for future scraping)"
    )

    # 8. SERVE
    serve_parser = subparsers.add_parser("serve", help="Start Web UI on localhost:8765")
    serve_parser.add_argument("--port", type=int, default=8766, help="Port (default: 8765)")
    serve_parser.add_argument("--host", default="127.0.0.1", help="Host (default: 127.0.0.1)")

    # 9. LIST
    list_parser = subparsers.add_parser("list", help="List professors and paper counts in DB")
    list_parser.add_argument("--details", "-d", action="store_true", help="Show paper titles for each professor")
    
    # Autocompletion hook
    if argcomplete:
        argcomplete.autocomplete(parser)
        
    args = parser.parse_args()
    cli_mode = args.command is not None  # started with a CLI subcommand → run once and exit

    # --- Dispatcher Loop ---
    while True:
        if args.command == "scout":
            await run_scout(args, config)
            if cli_mode: break
            args.command = None

        elif args.command == "research":
            await run_research(args)
            if cli_mode: break
            args.command = None

        elif args.command == "discover":
            await run_discover(args)
            if cli_mode: break
            args.command = None

        elif args.command == "idea":
            if not getattr(args, "keywords", None):
                keywords_input = await questionary.text("Topic / keywords (comma-separated):").ask_async()
                if keywords_input:
                    args.keywords = [k.strip() for k in keywords_input.split(",")]
                else:
                    args.command = None
                    continue
            await run_idea(args)
            if cli_mode: break
            args.command = None
            args.keywords = None

        elif args.command == "query":
            await run_query(args)
            if cli_mode: break
            args.command = None

        elif args.command == "clipper":
            run_clipper(args)
            if cli_mode: break
            args.command = None

        elif args.command == "batch":
            await run_batch(args)
            if cli_mode: break
            args.command = None

        elif args.command == "serve":
            import uvicorn
            from src.api.server import app
            print(f"🌐 Research Toolkit Web UI → http://{args.host}:{args.port}")
            uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
            break

        elif args.command == "rg-login":
            ok = await ResearchGateScraper.interactive_login()
            if ok:
                print("✅ Login successful. Session saved.")
            else:
                print("❌ Login failed or cancelled.")
            if cli_mode: break
            args.command = None

        elif args.command == "list":
            await run_list(args, config)
            if cli_mode: break
            args.command = None

        elif args.command == "citation":
            print("Citation verifying not fully wired in CLI yet.")
            if cli_mode: break
            args.command = None

        elif args.command == "login":
            auth = AuthManager()
            if args.service.lower() == "researchgate":
                await auth.interactive_login_session()
            else:
                print(f"Login for service '{args.service}' not supported yet.")
            if cli_mode: break
            args.command = None

        else:
            # Default behavior if no command: Show interactive menu
            choice = await questionary.select(
                "What would you like to do?",
                choices=[
                    "🧠 Idea Finder (collect + generate ideas)",
                    "🔎 Search ideas database",
                    "🔍 Scout Professors",
                    "🔐 Login to ResearchGate",
                    "📊 Database summary",
                    "📋 Manage Clips (Server)",
                    "🚪 Exit"
                ]
            ).ask_async()

            if choice is None or choice == "🚪 Exit":
                print("Goodbye!")
                break
            elif choice == "🧠 Idea Finder (collect + generate ideas)":
                args.command = "idea"
                args.keywords = None
                args.sources = None
                args.count = 10
                args.mode = "search"
            elif choice == "🔎 Search ideas database":
                args.command = "query"
                args.term = None
                args.source = None
                args.metric = "views"
                args.limit = 10
                args.semantic = False
            elif choice == "🔍 Scout Professors":
                args.command = "scout"
                args.professor = None
            elif choice == "🔐 Login to ResearchGate":
                auth = AuthManager()
                await auth.interactive_login_session()
                args.command = None
            elif choice == "📊 Database summary":
                args.command = "list"
                args.details = False
            elif choice == "📋 Manage Clips (Server)":
                print("Note: Running server blocks the CLI. Use Ctrl+C to stop.")
                run_clipper(argparse.Namespace(start_server=True, set_project=None))

async def run_research(args):
    """Professor research pipeline: publications → overlap analysis → email generation."""
    from src.modules.professor_scout.research_pipeline import (
        ResearchPipeline, load_profile, print_result
    )

    # Load candidate profile
    profile_path = getattr(args, "profile", "") or \
        os.getenv("CANDIDATE_PROFILE_PATH", "")
    candidate_profile = load_profile(profile_path)

    if not candidate_profile:
        print("⚠️  No candidate profile loaded. Results may be less targeted.")

    pipeline = ResearchPipeline()
    result = await pipeline.run(
        professor_name=args.professor,
        institution=getattr(args, "institution", ""),
        email=getattr(args, "email", ""),
        gender=getattr(args, "gender", "M"),
        context=getattr(args, "context", ""),
        candidate_profile=candidate_profile,
        lang=getattr(args, "lang", "fr"),
        candidate_story=getattr(args, "story", ""),
        since_year=getattr(args, "since_year", 2021),
        scholar_url=getattr(args, "scholar_url", ""),
        tracking_json_path=getattr(args, "tracking", "") or None,
        position_id=getattr(args, "position_id", "") or None,
    )

    print_result(result)

    # Offer to save email draft to file
    if result.get("email_body") and sys.stdin.isatty():
        save = await questionary.confirm("Save email draft to file?").ask_async()
        if save:
            safe_name = args.professor.replace(" ", "_")
            out_path = f"output/email_draft_{safe_name}.txt"
            os.makedirs("output", exist_ok=True)
            with open(out_path, "w") as f:
                f.write(f"Subject: {result.get('email_subject', '')}\n\n")
                f.write(result["email_body"])
            print(f"💾 Saved to {out_path}")


async def run_discover(args):
    """Discover potential PhD supervisors by topic keywords."""
    from src.modules.professor_scout.discover_pipeline import DiscoverPipeline
    from src.modules.professor_scout.research_pipeline import load_profile
    from datetime import date

    profile_path = getattr(args, "profile", "") or \
        os.getenv("CANDIDATE_PROFILE_PATH", "")
    candidate_profile = load_profile(profile_path)
    if not candidate_profile:
        print("⚠️  No candidate profile loaded — results will be ranked by paper count only.")

    pipeline = DiscoverPipeline()
    result = await pipeline.run(
        keywords=args.keywords,
        sources=getattr(args, "sources", ["arxiv", "dblp"]),
        since_year=getattr(args, "since_year", 2022),
        min_papers=getattr(args, "min_papers", 2),
        top_n=getattr(args, "top", 10),
        candidate_profile=candidate_profile,
        categories=getattr(args, "categories", None),
    )

    _print_discover_result(result)

    fmt = getattr(args, "format", "txt")
    save_path = getattr(args, "save", "")
    if not save_path:
        slug = args.keywords[0].replace(" ", "_")[:20]
        today = date.today().strftime("%Y%m%d")
        save_path = os.path.join(os.getcwd(), f"discover_{slug}_{today}.{fmt}")

    _save_discover_result(result, save_path, fmt)
    print(f"\n💾 Saved: {save_path}")
    print(f"💡 Other formats: --format md  |  --format xlsx  |  PDF: amir pdf {os.path.basename(save_path.replace(f'.{fmt}', '.md'))}")

    # --- Export to tracking.json ---
    tracking_path = getattr(args, "tracking", "")
    position_id   = getattr(args, "position_id", "")
    if tracking_path and position_id:
        _export_discover_to_tracking(result.get("ranked", []), tracking_path, position_id)

    ranked = result.get("ranked", [])
    if not ranked:
        return

    # --- Integration: pick a candidate and run research pipeline ---
    pick = getattr(args, "pick", 0)

    if not pick and sys.stdin.isatty():
        choices = [
            f"{i}. {c['name']}  [{c.get('affiliation') or '?'}]  score={c.get('score', 0):.2f}"
            for i, c in enumerate(ranked, 1)
        ] + ["— Skip (do not research now)"]
        selection = await questionary.select(
            "Run research pipeline on which candidate?",
            choices=choices,
        ).ask_async()
        if selection and not selection.startswith("—"):
            pick = int(selection.split(".")[0])

    if pick and 1 <= pick <= len(ranked):
        candidate = ranked[pick - 1]
        print(f"\n🔬 Running research pipeline on: {candidate['name']}...\n")
        await _research_from_candidate(
            candidate=candidate,
            candidate_profile=candidate_profile,
            gender=getattr(args, "pick_gender", "M"),
            lang=getattr(args, "pick_lang", "fr"),
            story=getattr(args, "pick_story", ""),
            professor_email=getattr(args, "pick_email", ""),
        )


async def _research_from_candidate(
    candidate: dict,
    candidate_profile: str,
    gender: str = "M",
    lang: str = "fr",
    story: str = "",
    professor_email: str = "",
):
    """Run the full research pipeline on a candidate discovered via discover."""
    from src.modules.professor_scout.research_pipeline import ResearchPipeline, print_result

    pipeline = ResearchPipeline()
    result = await pipeline.run(
        professor_name=candidate["name"],
        institution=candidate.get("affiliation", ""),
        email=professor_email,
        gender=gender,
        candidate_profile=candidate_profile,
        candidate_story=story,
        lang=lang,
    )
    print_result(result)

    if result.get("email_body") and sys.stdin.isatty():
        import json as _json
        save = await questionary.confirm("Save email draft to file?").ask_async()
        if save:
            safe_name = candidate["name"].replace(" ", "_")
            out_path = f"output/email_draft_{safe_name}.txt"
            os.makedirs("output", exist_ok=True)
            with open(out_path, "w") as f:
                f.write(f"Subject: {result.get('email_subject', '')}\n\n")
                f.write(result["email_body"])
            print(f"💾 Saved to {out_path}")


def _export_discover_to_tracking(ranked: list, tracking_path: str, position_id: str):
    """Append discover results as candidate_supervisors in tracking.json."""
    import json as _json
    from datetime import date

    try:
        with open(os.path.expanduser(tracking_path)) as f:
            data = _json.load(f)
    except (FileNotFoundError, _json.JSONDecodeError):
        data = {}

    if position_id not in data:
        data[position_id] = {}

    candidates = [
        {
            "name": c["name"],
            "affiliation": c.get("affiliation", ""),
            "score": c.get("score", 0.0),
            "why": c.get("why", ""),
            "papers_count": c.get("papers_count", 0),
            "key_papers": c.get("paper_titles", [])[:3],
            "sources": c.get("sources", []),
            "status": "discovered",
            "discovered_date": date.today().isoformat(),
        }
        for c in ranked
    ]

    existing = data[position_id].get("candidate_supervisors", [])
    existing_names = {e["name"] for e in existing}
    new_entries = [c for c in candidates if c["name"] not in existing_names]
    data[position_id]["candidate_supervisors"] = existing + new_entries

    with open(os.path.expanduser(tracking_path), "w") as f:
        _json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"\n📎 {len(new_entries)} candidates exported to {tracking_path} [{position_id}]")


def _print_discover_result(result: dict):
    keywords = " + ".join(result.get("keywords", []))
    arxiv_n = result["papers_found"]["arxiv"]
    dblp_n  = result["papers_found"]["dblp"]
    ranked  = result.get("ranked", [])

    print(f"\n{'='*60}")
    print(f"  DISCOVER — {keywords}")
    print(f"{'='*60}")
    s2_n = result["papers_found"].get("semantic_scholar", 0)
    sources_line = f"ArXiv: {arxiv_n} | DBLP: {dblp_n}" + (f" | S2: {s2_n}" if s2_n else "")
    print(f"  {sources_line} papers")
    print(f"  Unique authors found: {result['authors_found']}")
    print(f"  Top {len(ranked)} candidates:\n")

    if not ranked:
        print("  (no candidates found — try --min-papers 1 or broader keywords)")
        return

    bar_chars = "█▊▌▎"

    for i, c in enumerate(ranked, 1):
        score  = c.get("score", 0.0)
        bar_w  = int(score * 20)
        bar    = "█" * bar_w + "░" * (20 - bar_w)
        name   = c["name"]
        affil  = c.get("affiliation") or "institution unknown"
        why    = c.get("why", "")
        n_pap  = c.get("papers_count", 0)
        years  = c.get("years", [])
        yr_rng = f"{min(years)}–{max(years)}" if years else "?"
        srcs   = "/".join(c.get("sources", []))

        print(f"  {i:2}. {name}")
        print(f"      {affil}")
        print(f"      [{bar}] {score:.2f}  |  {n_pap} papers ({yr_rng})  [{srcs}]")
        if why:
            print(f"      → {why}")
        titles = c.get("paper_titles", [])[:3]
        for t in titles:
            print(f"        • {t[:75]}")
        print()

    print(f"{'='*60}")
    note = result.get("note", "")
    if note:
        print(f"  ℹ️  {note}")


def _save_discover_result(result: dict, path: str, fmt: str):
    """Write discover results to file in the requested format."""
    if fmt == "txt":
        _write_discover_txt(result, path)
    elif fmt == "md":
        _write_discover_md(result, path)
    elif fmt == "xlsx":
        _write_discover_xlsx(result, path)


def _write_discover_txt(result: dict, path: str):
    lines = []
    keywords = " + ".join(result.get("keywords", []))
    ranked = result.get("ranked", [])
    lines.append(f"DISCOVER RESULTS — {keywords}")
    lines.append(f"ArXiv: {result['papers_found']['arxiv']} papers | DBLP: {result['papers_found']['dblp']} papers")
    lines.append(f"Unique authors: {result['authors_found']} | Showing: {len(ranked)}")
    lines.append("=" * 60)
    for i, c in enumerate(ranked, 1):
        years = c.get("years", [])
        yr = f"{min(years)}-{max(years)}" if years else "?"
        lines.append(f"\n{i}. {c['name']}")
        lines.append(f"   Institution : {c.get('affiliation') or 'unknown'}")
        lines.append(f"   Score       : {c.get('score', 0):.2f}  |  Papers: {c.get('papers_count', 0)} ({yr})")
        lines.append(f"   Sources     : {', '.join(c.get('sources', []))}")
        if c.get("why"):
            lines.append(f"   Relevance   : {c['why']}")
        for t in c.get("paper_titles", [])[:4]:
            lines.append(f"   • {t}")
    lines.append("\n" + "=" * 60)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def _write_discover_md(result: dict, path: str):
    keywords = " + ".join(result.get("keywords", []))
    ranked = result.get("ranked", [])
    lines = [
        f"# Discover — {keywords}",
        f"",
        f"| Source | Papers |",
        f"|--------|--------|",
        f"| ArXiv  | {result['papers_found']['arxiv']} |",
        f"| DBLP   | {result['papers_found']['dblp']} |",
        f"| Unique authors | {result['authors_found']} |",
        f"",
        f"---",
        f"",
    ]
    for i, c in enumerate(ranked, 1):
        years = c.get("years", [])
        yr = f"{min(years)}–{max(years)}" if years else "?"
        score = c.get("score", 0)
        bar_w = int(score * 20)
        bar = "█" * bar_w + "░" * (20 - bar_w)
        lines.append(f"## {i}. {c['name']}")
        lines.append(f"")
        lines.append(f"**Institution:** {c.get('affiliation') or '_unknown_'}  ")
        lines.append(f"**Score:** `[{bar}]` {score:.2f} | **Papers:** {c.get('papers_count', 0)} ({yr}) | **Sources:** {', '.join(c.get('sources', []))}")
        if c.get("why"):
            lines.append(f"")
            lines.append(f"> {c['why']}")
        titles = c.get("paper_titles", [])[:4]
        if titles:
            lines.append(f"")
            for t in titles:
                lines.append(f"- {t}")
        lines.append(f"")
        lines.append(f"---")
        lines.append(f"")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def _write_discover_xlsx(result: dict, path: str):
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        print("⚠️  openpyxl not installed. Run: uv pip install openpyxl")
        return

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Discover Results"

    # Header row
    headers = ["Rank", "Name", "Institution", "Score", "Papers", "Year Range",
               "Sources", "Relevance", "Key Papers"]
    header_fill = PatternFill("solid", fgColor="1F4E79")
    header_font = Font(bold=True, color="FFFFFF")
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    # Data rows
    for i, c in enumerate(result.get("ranked", []), 1):
        years = c.get("years", [])
        yr = f"{min(years)}-{max(years)}" if years else "?"
        titles = " | ".join(c.get("paper_titles", [])[:4])
        row = [
            i,
            c["name"],
            c.get("affiliation") or "",
            round(c.get("score", 0), 2),
            c.get("papers_count", 0),
            yr,
            ", ".join(c.get("sources", [])),
            c.get("why", ""),
            titles,
        ]
        for col, val in enumerate(row, 1):
            ws.cell(row=i + 1, column=col, value=val)

    # Column widths
    for col, width in zip("ABCDEFGHI", [6, 30, 30, 8, 8, 12, 12, 50, 80]):
        ws.column_dimensions[col].width = width

    wb.save(path)


async def run_batch(args):
    """Batch research: run pipeline on multiple professors from a YAML file."""
    from src.modules.professor_scout.batch_pipeline import (
        BatchPipeline, load_batch_yaml, write_comparison_table,
    )
    from datetime import date

    yaml_path = os.path.expanduser(args.yaml_file)
    if not os.path.exists(yaml_path):
        print(f"❌ YAML file not found: {yaml_path}")
        return

    print(f"📂 Loading batch config: {yaml_path}")
    config_data = load_batch_yaml(yaml_path)

    professors = config_data.get("professors", [])
    if not professors:
        print("❌ No professors listed in YAML. Add a 'professors:' key.")
        return

    candidate_profile = config_data.get("candidate_profile", "")
    profile_path = config_data.get("candidate_profile_path", "") or \
        os.getenv("CANDIDATE_PROFILE_PATH", "")
    if profile_path and not candidate_profile:
        from src.modules.professor_scout.research_pipeline import load_profile
        candidate_profile = load_profile(profile_path)

    lang = config_data.get("lang", "fr")
    since_year = config_data.get("since_year", 2021)
    concurrency = getattr(args, "concurrency", None) or config_data.get("concurrency", 3)
    output_dir = getattr(args, "output_dir", "output")
    candidate_story = config_data.get("candidate_story", "")

    print(f"   {len(professors)} professors | lang={lang} | since={since_year} | concurrency={concurrency}")

    pipeline = BatchPipeline(concurrency=concurrency)
    results = await pipeline.run(
        professors=professors,
        candidate_profile=candidate_profile,
        candidate_story=candidate_story,
        lang=lang,
        since_year=since_year,
        output_dir=output_dir,
    )

    save_path = getattr(args, "save", "") or \
        os.path.join(os.getcwd(), f"batch_results_{date.today().strftime('%Y%m%d')}.md")
    write_comparison_table(results, save_path)

    ok = sum(1 for r in results if not r.get("error"))
    fail = len(results) - ok
    print(f"\n✅ Batch complete: {ok} succeeded, {fail} failed")
    print(f"📊 Table: {save_path}")
    print(f"📧 Drafts in: {output_dir}/")


async def run_list(args, config):
    db = DatabaseManager(config.get('paths', {}).get('database', 'data/database.sqlite'))
    summary = db.get_professor_summary()
    
    print("\n📊 --- Database Summary ---")
    if not summary:
        print("Empty database. No papers found.")
    else:
        for prof, total, en, fa, fr in summary:
            print(f"👤 {prof}: {total} total papers")
            print(f"   (🇬🇧 EN: {en}, 🇮🇷 FA: {fa}, 🇫🇷 FR: {fr})")
            if hasattr(args, 'details') and args.details:
                papers = db.get_papers_by_professor(prof)
                for i, (title, link) in enumerate(papers, 1):
                    print(f"    {i}. {title}")
    print("-" * 30)

async def run_scout(args, config):
    db = DatabaseManager(config.get('paths', {}).get('database', 'data/database.sqlite'))
    target_professors = []
    
    # Logic:
    # 1. If --professor is given, check if it matches a config entry (to get affiliations etc).
    #    If not in config, create a temporary Ad-Hoc entry.
    # 2. If NO --professor is given, show interactive list from config.
    
    if args.professor:
        # Try to find in config to merge details
        found_in_config = next((p for p in config.professors if p['name'].lower() == args.professor.lower()), None)
        if found_in_config:
            print(f"✅ Found '{args.professor}' in config. Loading details...")
            target_professors = [found_in_config]
        else:
            print(f"⚠️ '{args.professor}' not found in config. Running in Ad-Hoc mode (Accuracy might be lower without affiliations).")
            target_professors = [{'name': args.professor}]
            
    else:
        # Interactive Selection
        all_profs = config.professors
        
        choices = [p['name'] for p in all_profs] + [
            questionary.Separator(),
            "➕ Add New Professor",
            "🌐 All Professors", 
            "🔙 Cancel"
        ]
        
        choice = await questionary.select("Select a professor to research:", choices=choices).ask_async()
        
        if choice == "🔙 Cancel":
            return
            
        elif choice == "➕ Add New Professor":
            print("\n💡 Tip: You can paste a mix of Name, Email, LinkedIn, ResearchGate, etc.")
            print("   Example: 'John Doe, PhD at MIT. john@mit.edu, github.com/johndoe'")
            
            # Custom key bindings for Smart Input: Enter=Submit, Shift-Enter=NewLine
            kb = KeyBindings()
            
            @kb.add("enter")
            def _(event):
                event.current_buffer.validate_and_handle()
                
            @kb.add("escape", "enter") # Alt-Enter / Option-Enter
            def _(event):
                event.current_buffer.insert_text("\n")
                
            @kb.add("c-z") # Control+Z (Undo)
            def _(event):
                event.current_buffer.undo()
                
            @kb.add("c-y") # Control+Y (Redo)
            def _(event):
                event.current_buffer.redo()

            print("Paste/Type details. Press [Enter] to submit, [Alt+Enter] (Esc then Enter) for new line.")
            session = PromptSession(key_bindings=kb)
            raw_input = await session.prompt_async(
                HTML("<ansigreen>?</ansigreen> <ansibold>Paste all professor details here (Smart Input):</ansibold> "),
                multiline=True
            )
            
            if not raw_input: return
            
            print("🧠 Analyzing details with AI...")
            ai = AIHandler()
            parsed_data = await ai.parse_professor_details(raw_input)
            
            name = parsed_data.get("name")
            if not name:
                # Fallback if AI couldn't find a name
                name = await questionary.text("AI couldn't detect a name. Please enter it manually:").ask_async()
                if not name: return
            
            # Show what AI found for confirmation
            print("\n🔍 AI detected these details:")
            for key, val in parsed_data.items():
                if val: print(f"   - {key.capitalize()}: {val}")
            
            confirm = await questionary.confirm("Save these details?").ask_async()
            if not confirm: return
            
            # --- NEW: Autonomous Recursive Research Enhancement ---
            deep_res = await questionary.confirm("🔍 Perform Autonomous Deep Research (Find more links/papers)?").ask_async()
            if deep_res:
                scout = AutonomousScout(ai)
                enriched_data = await scout.research_professor(parsed_data)
                parsed_data.update(enriched_data)
                
                # Show enriched results
                print("\n✅ Deep Research Complete. Enriched info:")
                for key, val in parsed_data.items():
                    if val and key != "raw_content": print(f"   - {key.capitalize()}: {val}")

            # Extract basic fields for the add_professor method
            affs = parsed_data.pop("affiliations", [])
            orcid = parsed_data.pop("orcid", "")
            url = parsed_data.get("researchgate") or parsed_data.get("website", "")
            
            # Save to config (parsed_data now contains extra fields like email, github, linkedin)
            name = parsed_data.pop("name", name) # Ensure we use the latest name but don't pass twice
            config.add_professor(name, affs, orcid, url, **parsed_data)
            
            # Reload target
            target_professors = [p for p in config.professors if p['name'] == name]

        elif choice == "🌐 All Professors":
            target_professors = all_profs
        else:
            # Get the full dict for the selected name
            target_professors = [p for p in all_profs if p['name'] == choice]

    # ... Setup Components ...
    ai_handler = AIHandler()
    tts_engine = MicrosoftEdgeTTS()
    processor = ContentProcessor(ai_handler, tts_engine)
    downloader = PDFDownloader("data/raw_papers")
    verifier = IdentityVerifier(ai_handler)
    rg_scraper = ResearchGateScraper()

    for prof in target_professors:
        print(f"\n🔍 --- Processing: {prof['name']} ---")
        
        # Show DB status
        existing_papers = db.get_papers_by_professor(prof['name'])
        print(f"📊 Database: {len(existing_papers)} papers already saved for this professor.")
        
        # Determine URL
        profile_url = None
        if 'url' in prof:
             profile_url = prof['url']
        else:
            # Check global sites list
            name_slug = prof['name'].replace(" ", "-")
            for site in config.sites:
                if name_slug in site or prof['name'] in site: 
                    profile_url = site
                    break
        
        if not profile_url:
            print(f"🔍 No URL provided for {prof['name']}. Attempting auto-discovery...")
            query = f"{prof['name']} ResearchGate"
            results = WebUtils.search(query, max_results=1)
            if results:
                profile_url = results[0]['href']
                print(f"   🔗 Discovered URL: {profile_url}")
            else:
                 print(f"❌ Could not find a profile for {prof['name']}. Skipping.")
                 continue

        if profile_url:
            print(f"🔗 Target profile URL: {profile_url}")
            result = await rg_scraper.get_papers(profile_url)
            papers = result.get("papers", [])
            total_on_profile = result.get("total_count", 0)
            
            if papers:
                print(f"📄 Found {total_on_profile} total publications on ResearchGate.")
                print(f"✨ Extracted top {len(papers)} candidate papers:")
                for i, p in enumerate(papers[:5], 1): # Show top 5
                    print(f"   {i}. {p['title']}")
                
                if len(papers) > 5:
                    print(f"   ... and {len(papers)-5} more.")
                
                # Prototype: Ask to process
                do_process = await questionary.confirm("Download and analyze these papers?").ask_async()
                
                if do_process:
                    # Select Language
                    lang = await questionary.select(
                        "Select Summary Language:",
                        choices=["English", "Persian", "French"]
                    ).ask_async()

                    print(f"\n🚀 Starting analysis pipeline (Language: {lang})...")
                    
                    # Ensure output dir exists
                    base_out_dir = os.path.join("data", "papers", prof['name'].replace(" ", "_"))
                    if lang.lower() == "persian":
                        prof_dir = os.path.join(base_out_dir, "fa")
                    elif lang.lower() == "french":
                        prof_dir = os.path.join(base_out_dir, "fr")
                    else:
                        prof_dir = base_out_dir
                    
                    os.makedirs(prof_dir, exist_ok=True)
                    
                    for i, paper in enumerate(papers): # Process all found papers
                        print(f"\n--- Processing Paper {i+1}: {paper['title']} ---")
                        
                        # 0. Check Disk Duplicate (Language specific)
                        safe_name = "".join(c for c in paper['title'] if c.isalnum() or c in (' ', '-', '_')).strip()[:50]
                        file_path = os.path.join(prof_dir, f"{safe_name}.md")
                        
                        if os.path.exists(file_path):
                            # Also check if it's in DB (just to display skipping correctly)
                            print(f"   ⏩ Skipping: {lang} summary already exists on disk.")
                            continue

                        # 1. Fetch / Download
                        # For RG, the link is often the abstract page. 
                        print("   📥 Fetching paper content/abstract...")
                        paper_content = await WebUtils.fetch_page_text(paper['link'])
                        
                        if paper_content:
                            # 2. Try PDF Download
                            pdf_url = paper['link'] if ".pdf" in paper['link'].lower() else await WebUtils.find_pdf_link(paper['link'])
                            
                            if pdf_url:
                                print(f"   📥 Attempting PDF download from: {pdf_url}")
                                pdf_path = await downloader.download(pdf_url, f"{safe_name}.pdf")
                                if pdf_path:
                                    print(f"   📥 PDF saved: {pdf_path}")
                            else:
                                print("   ℹ️ No direct PDF link found. Summary based on page text only.")
                                    
                            # 3. Summarize
                            print(f"   🧠 Generating {lang} summary...")
                            summary = await processor.generate_summary(paper_content, language=lang)
                            print(f"\n📝 Summary ({lang}):\n{summary[:300]}...\n")
                            
                            # 4. Add to DB
                            db.add_paper(prof['name'], paper['title'], paper['link'], summary, language=lang)
                            print(f"   ✅ Saved to Database ({lang}).")

                            # 5. Save to File (Markdown)
                            with open(file_path, "w", encoding="utf-8") as f:
                                f.write(f"# {paper['title']}\n\n")
                                f.write(f"**Link:** {paper['link']}\n\n")
                                f.write(f"## Summary ({lang})\n{summary}\n\n")
                                f.write(f"## Original Content (Snippet)\n{paper_content[:2000]}...\n")
                            print(f"   💾 Saved to file: {file_path}")

                        else:
                            print("   ⚠️ Could not fetch content.")
                            
                    print("\n✅ Batch processing complete.")
            else:
                print("   ⚠️ No papers found on the profile.")

async def run_idea(args):
    from src.modules.idea_generator.synthesizer import IdeaSynthesizer

    topic = " ".join(args.keywords) if args.keywords else ""
    if not topic:
        topic = await questionary.text("Topic / keywords:").ask_async()
    if not topic:
        return

    sources = getattr(args, "sources", None)
    count   = getattr(args, "count", 10)
    mode    = getattr(args, "mode", "search")

    synth = IdeaSynthesizer()
    ideas = await synth.run(topic, idea_count=count, sources=sources, mode=mode)

    if not ideas:
        print("No ideas generated. Check API keys or try a different topic.")
        return

    print(f"\n{'='*60}")
    print(f"  {len(ideas)} ideas for: '{topic}'")
    print(f"{'='*60}\n")

    for i, idea in enumerate(ideas, 1):
        if "error" in idea:
            print(f"[ERROR] {idea['error']}")
            continue
        print(f"{'─'*60}")
        print(f"[{i}] {idea.get('title', 'Untitled')}")
        print(f"  Problem    : {idea.get('problem', '')}")
        print(f"  Solution   : {idea.get('solution', '')}")
        print(f"  Benefits   : {idea.get('who_benefits', '')}")
        print(f"  Effort     : {idea.get('effort', '')}  |  Category: {idea.get('category', '')}")
        print(f"  Unique     : {idea.get('why_unique', '')}")
        insps = idea.get("inspiration", [])
        if insps:
            print(f"  Sources    : {' | '.join(insps)}")
    print(f"\n{'='*60}")


async def run_query(args):
    """Search the collected ideas database — keyword, semantic, or trending."""
    from src.modules.idea_generator.synthesizer import IdeaSynthesizer
    from src.modules.idea_generator.connectors.youtube import YouTubeConnector

    synth    = IdeaSynthesizer()
    term     = getattr(args, "term", None)
    source   = getattr(args, "source", None)
    metric   = getattr(args, "metric", "views")
    limit    = getattr(args, "limit", 10)
    semantic = getattr(args, "semantic", False)
    lang     = getattr(args, "lang", None)
    region   = getattr(args, "region", None)
    trending = getattr(args, "trending", False)

    # --- Trending mode: fetch directly from platform, skip DB ---
    if trending:
        if source == "youtube" or (not source and not term):
            region_label = region or "US"
            print(f"Fetching YouTube trending [{region_label}] ...")
            yt = YouTubeConnector()
            items = await yt.get_trending(topic=term or "", max_results=limit)
            if region:
                # get_trending uses regionCode via a separate call; re-fetch with region
                params_override = {"regionCode": region, "maxResults": min(limit, 50),
                                   "chart": "mostPopular", "part": "snippet,statistics",
                                   "key": yt._api_key}
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    async with session.get(f"{yt._BASE}/videos", params=params_override) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            from datetime import datetime
                            items = []
                            for v in data.get("items", []):
                                sn = v["snippet"]; st = v.get("statistics", {})
                                pub = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00")) if sn.get("publishedAt") else None
                                items.append(type("I", (), {  # quick namespace
                                    "source": "youtube", "source_id": v["id"],
                                    "title": sn.get("title",""), "url": f"https://www.youtube.com/watch?v={v['id']}",
                                    "author": sn.get("channelTitle",""),
                                    "views": int(st.get("viewCount",0)), "likes": int(st.get("likeCount",0)),
                                    "comments": int(st.get("commentCount",0)),
                                    "description": sn.get("description","")[:120],
                                    "published_at": pub,
                                })())
            synth.db.upsert_many(items)
            _print_results(items, term or "trending", source or "youtube", metric, limit, mode_label=f"trending [{region or 'US'}]")
            return

    # --- Normal mode: requires a search term ---
    if not term:
        if sys.stdin.isatty():
            term = await questionary.text("Search: ").ask_async()
        if not term:
            return

    # If language specified and source is youtube, re-collect with lang filter
    if lang and source == "youtube":
        print(f"Collecting YouTube videos [lang={lang}] for '{term}' ...")
        yt = YouTubeConnector()
        items = await yt.search(term, max_results=50, language=lang)
        synth.db.upsert_many(items)
        synth.vs.upsert_many(items)

    def _fetch(term, source, metric, limit, semantic):
        if semantic:
            return synth.semantic_search(term, source=source, top_k=limit), "semantic"
        return synth.query_top(term, source=source, metric=metric, limit=limit), f"keyword -> sort by {metric}"

    results, mode_label = _fetch(term, source, metric, limit, semantic)
    if lang:
        mode_label += f" | lang={lang}"

    if not results:
        src_label = f"[{source}] " if source else ""
        print(f"\nNo data found for {src_label}'{term}'.")

        if sys.stdin.isatty():
            collect = await questionary.confirm(
                "Collect data now from all sources?",
                default=True,
            ).ask_async()
            if not collect:
                return
        else:
            print("Auto-collecting data (non-interactive mode)...")

        print(f"Collecting data for '{term}' ...")
        await synth.collect(term, sources=[source] if source else None)
        results, mode_label = _fetch(term, source, metric, limit, semantic)
        if not results:
            print("Still no results after collection. Try broader keywords.")
            return

    source_label = source or "all sources"
    _print_results(results, term, source_label, metric, limit, mode_label)


def _print_results(results, term, source_label, metric, limit, mode_label=""):
    """Shared result printer for both normal query and trending."""
    metric_icons = {"views": "👁", "likes": "♥", "stars": "⭐", "citations": "📚",
                    "comments": "💬", "score": "🎯"}

    # Support both dict (from DB) and object (from connector) results
    def _get(item, key, default=None):
        if isinstance(item, dict):
            return item.get(key, default)
        return getattr(item, key, default)

    label = f"[{source_label}]" if source_label != "all sources" else "[all sources]"
    header = f"  {len(results)} results for '{term}' {label}"
    if mode_label:
        header += f"  ({mode_label})"

    print(f"\n{'='*60}")
    print(header)
    print(f"{'='*60}")

    for i, item in enumerate(results, 1):
        src        = _get(item, "source", "?")
        title      = (_get(item, "title") or "")[:70]
        author     = (_get(item, "author") or "")[:30]
        url        = _get(item, "url", "")
        score      = _get(item, "score")
        metric_val = _get(item, metric) or _get(item, "score") or 0
        icon       = metric_icons.get(metric, "•")

        print(f"\n{i:2}. [{src}] {title}")
        if author:
            print(f"    👤 {author}")
        if score is not None:
            print(f"    🎯 {score:.3f}  {icon} {metric_val:,}")
        else:
            print(f"    {icon} {metric_val:,}")
        print(f"    🔗 {url}")

    note = ("Note: results are from collected data only, not all of YouTube/GitHub/etc. "
            "Run with broader keywords to get more coverage.")
    print(f"\n  ℹ️  {note}")
    print(f"{'='*60}")


def run_clipper(args):
    storage = ClipStorage()
    if args.set_project:
        storage.set_active_project(args.set_project)
        print(f"Active project set to: {args.set_project}")
    
    if args.start_server:
        print("Starting Clipping Server at http://127.0.0.1:8000...")
        print("Docs at http://127.0.0.1:8000/docs")
        clip_server.start_server()

if __name__ == "__main__":
    if "clipper" in sys.argv and "--start-server" in sys.argv:
        run_clipper(argparse.Namespace(command="clipper", start_server=True, set_project=None))
    elif "serve" in sys.argv:
        import argparse as _ap
        _p = _ap.ArgumentParser()
        _p.add_argument("command")
        _p.add_argument("--port", type=int, default=8766)
        _p.add_argument("--host", default="127.0.0.1")
        _args, _ = _p.parse_known_args()
        import uvicorn
        from src.api.server import app
        print(f"🌐 Research Toolkit Web UI → http://{_args.host}:{_args.port}")
        uvicorn.run(
            "src.api.server:app",
            host=_args.host,
            port=_args.port,
            reload=True,
            reload_dirs=["src/api"],
            log_level="warning",
        )
    else:
        asyncio.run(main())

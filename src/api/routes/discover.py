from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from src.modules.professor_scout.discover_pipeline import DiscoverPipeline, ALL_SOURCES
from src.core import search_cache
from src.core.embedder import is_available as semantic_available
import os

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


async def _run_pipeline(
    keywords: list[str],
    src_list: list[str],
    since_year: int,
    min_papers: int,
    profile: str,
    lang_filter: list[str] = None,
    ranking_mode: str = "bm25",
) -> list:
    pipeline = DiscoverPipeline()
    result = await pipeline.run(
        keywords=keywords, sources=src_list, since_year=since_year,
        min_papers=min_papers, top_n=30, candidate_profile=profile,
        lang_filter=lang_filter or None, ranking_mode=ranking_mode,
    )
    ranked = result.get("ranked", [])
    if not ranked and min_papers > 1:
        result2 = await pipeline.run(
            keywords=keywords, sources=src_list, since_year=since_year,
            min_papers=1, top_n=30, candidate_profile=profile,
            lang_filter=lang_filter or None, ranking_mode=ranking_mode,
        )
        return result2.get("ranked", []), True
    return ranked, False


async def _refresh_cache(keywords, src_list, since_year, profile, lang_filter=None):
    """Background task: re-run pipeline and update cache silently."""
    try:
        ranked, _ = await _run_pipeline(keywords, src_list, since_year, 2, profile, lang_filter)
        if ranked:
            search_cache.set(keywords, src_list, since_year, ranked)
    except Exception as e:
        print(f"[cache refresh] error: {e}")


@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(request, "home.html", {"active": "home"})


@router.get("/discover", response_class=HTMLResponse)
async def discover(
    request: Request,
    background_tasks: BackgroundTasks,
    q: str = "",
    min_papers: int = 2,
    since_year: int = 2020,
    sources: str = "all",
    lang: str = "fr",
    result_lang: str = "en,fr",
    ranking: str = "bm25",
    profile: str = "",
    country: str = "",
    force: bool = False,
):
    lang_filter = [c.strip() for c in result_lang.split(",") if c.strip()] if result_lang != "any" else []

    # LLM warning: check if any API key is set
    llm_warning = None
    if ranking == "llm":
        has_key = bool(os.getenv("DEEPSEEK_API_KEY") or os.getenv("GEMINI_API_KEY"))
        if not has_key:
            llm_warning = "No API key found. Set DEEPSEEK_API_KEY or GEMINI_API_KEY in .env to use LLM ranking."
            ranking = "bm25"

    ctx = {
        "active": "discover",
        "query": q,
        "min_papers": min_papers,
        "since_year": since_year,
        "sources": sources,
        "lang": lang,
        "result_lang": result_lang,
        "ranking": ranking,
        "llm_warning": llm_warning,
        "semantic_available": semantic_available(),
        "profile": profile,
        "country": country,
        "candidates": [],
        "error": None,
        "loading": False,
        "cache_info": None,
        "info": None,
        "country_warning": None,
    }

    if not q.strip():
        return templates.TemplateResponse(request, "discover.html", ctx)

    keywords = [k.strip() for k in q.split(",") if k.strip()]
    if sources == "all":
        src_list = list(ALL_SOURCES)
    elif "," in sources:
        src_list = [s.strip() for s in sources.split(",") if s.strip()]
    else:
        src_list = [sources]

    try:
        ranked = None
        cache_info = None

        if not force and ranking != "llm":
            cached = search_cache.get(keywords, src_list, since_year)
            if cached:
                ranked = cached["ranked"]
                # Apply lang filter to cached results (cache may have been built without filter)
                if lang_filter:
                    from src.modules.professor_scout.discover_pipeline import _is_latin_title
                    def _mostly_latin(c):
                        titles = c.get("paper_titles") or []
                        if not titles:
                            return True
                        latin_count = sum(1 for t in titles if _is_latin_title(t))
                        return latin_count / len(titles) >= 0.5
                    ranked = [c for c in ranked if _mostly_latin(c)]
                cache_info = cached
                if cached["is_stale"]:
                    background_tasks.add_task(_refresh_cache, keywords, src_list, since_year, profile, lang_filter)

        if ranked is None:
            ranked, used_fallback = await _run_pipeline(keywords, src_list, since_year, min_papers, profile, lang_filter, ranking)
            if ranked:
                search_cache.set(keywords, src_list, since_year, ranked)
            if used_fallback:
                ctx["info"] = f"No results with min_papers={min_papers} — showing results with min_papers=1"

        ctx["cache_info"] = cache_info

        # Post-search filter by country/institution
        if country.strip():
            terms = [t.strip().lower() for t in country.split(",") if t.strip()]
            filtered = [
                c for c in ranked
                if any(t in (c.get("affiliation") or "").lower() for t in terms)
            ]
            ctx["candidates"] = filtered if filtered else ranked
            ctx["country_warning"] = (
                f"Filter '{country}' matched {len(filtered)} of {len(ranked)} results."
                + (" Showing all (no affiliation data matched)." if not filtered else "")
            )
        else:
            ctx["candidates"] = ranked

    except Exception as exc:
        ctx["error"] = str(exc)

    return templates.TemplateResponse(request, "discover.html", ctx)

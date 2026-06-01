from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from src.modules.professor_scout.discover_pipeline import DiscoverPipeline, ALL_SOURCES
from src.core import search_cache

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


async def _run_pipeline(
    keywords: list[str],
    src_list: list[str],
    since_year: int,
    min_papers: int,
    profile: str,
    lang_filter: list[str] = None,
) -> list:
    """Run pipeline and return ranked candidates (empty list on error)."""
    pipeline = DiscoverPipeline()
    result = await pipeline.run(
        keywords=keywords,
        sources=src_list,
        since_year=since_year,
        min_papers=min_papers,
        top_n=30,
        candidate_profile=profile,
        lang_filter=lang_filter or None,
    )
    ranked = result.get("ranked", [])
    if not ranked and min_papers > 1:
        result2 = await pipeline.run(
            keywords=keywords,
            sources=src_list,
            since_year=since_year,
            min_papers=1,
            top_n=30,
            candidate_profile=profile,
            lang_filter=lang_filter or None,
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
    profile: str = "",
    country: str = "",
    force: bool = False,
):
    lang_filter = [c.strip() for c in result_lang.split(",") if c.strip()] if result_lang != "any" else []

    ctx = {
        "active": "discover",
        "query": q,
        "min_papers": min_papers,
        "since_year": since_year,
        "sources": sources,
        "lang": lang,
        "result_lang": result_lang,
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

        if not force:
            cached = search_cache.get(keywords, src_list, since_year)
            if cached:
                ranked = cached["ranked"]
                cache_info = cached
                if cached["is_stale"]:
                    background_tasks.add_task(_refresh_cache, keywords, src_list, since_year, profile, lang_filter)

        if ranked is None:
            ranked, used_fallback = await _run_pipeline(keywords, src_list, since_year, min_papers, profile, lang_filter)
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

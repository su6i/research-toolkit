from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from src.modules.professor_scout.discover_pipeline import DiscoverPipeline

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(request, "home.html", {"active": "home"})


@router.get("/discover", response_class=HTMLResponse)
async def discover(
    request: Request,
    q: str = "",
    min_papers: int = 2,
    since_year: int = 2020,
    sources: str = "all",
    lang: str = "fr",
    profile: str = "",
    country: str = "",
):
    ctx = {
        "active": "discover",
        "query": q,
        "min_papers": min_papers,
        "since_year": since_year,
        "sources": sources,
        "lang": lang,
        "profile": profile,
        "country": country,
        "candidates": [],
        "error": None,
        "loading": False,
    }

    if not q.strip():
        return templates.TemplateResponse(request, "discover.html", ctx)

    try:
        keywords = [k.strip() for k in q.split(",") if k.strip()]
        if sources == "all":
            src_list = ["arxiv", "dblp", "openalex"]
        elif "," in sources:
            src_list = [s.strip() for s in sources.split(",") if s.strip()]
        else:
            src_list = [sources]

        pipeline = DiscoverPipeline()
        result = await pipeline.run(
            keywords=keywords,
            sources=src_list,
            since_year=since_year,
            min_papers=min_papers,
            top_n=30,
            candidate_profile=profile,
        )
        ranked = result.get("ranked", [])

        # Auto-fallback: if no results with min_papers, retry with 1
        if not ranked and min_papers > 1:
            result_fallback = await DiscoverPipeline().run(
                keywords=keywords,
                sources=src_list,
                since_year=since_year,
                min_papers=1,
                top_n=30,
                candidate_profile=profile,
            )
            ranked = result_fallback.get("ranked", [])
            if ranked:
                ctx["info"] = f"No results with min_papers={min_papers} — showing results with min_papers=1"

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
            ctx["country_warning"] = None

    except Exception as exc:
        ctx["error"] = str(exc)

    return templates.TemplateResponse(request, "discover.html", ctx)

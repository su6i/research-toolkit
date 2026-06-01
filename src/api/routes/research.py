import json
import asyncio
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from src.modules.professor_scout.research_pipeline import ResearchPipeline

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


@router.get("/research", response_class=HTMLResponse)
async def research_page(
    request: Request,
    name: str = "",
    institution: str = "",
    lang: str = "fr",
    profile: str = "",
    keywords: str = "",
):
    return templates.TemplateResponse(request, "research.html", {
        "active": "research",
        "name": name,
        "institution": institution,
        "lang": lang,
        "profile": profile,
        "keywords": keywords,
    })


@router.get("/api/research/stream")
async def research_stream(
    name: str,
    institution: str = "",
    email: str = "",
    gender: str = "M",
    lang: str = "fr",
    profile: str = "",
    keywords: str = "",
):
    async def event_generator():
        def sse(event: str, data: dict) -> str:
            return f"event: {event}\ndata: {json.dumps(data)}\n\n"

        try:
            yield sse("progress", {"message": f"🔍 Searching papers for {name}…"})
            await asyncio.sleep(0.1)

            pipeline = ResearchPipeline()
            yield sse("progress", {"message": "📚 Fetching from ArXiv and DBLP…"})

            result = await pipeline.run(
                professor_name=name,
                institution=institution,
                candidate_profile=profile or "AI, machine learning, NLP researcher",
                lang=lang,
                gender=gender,
                email=email or "",
            )

            yield sse("progress", {"message": "✉️ Generating email draft…"})
            await asyncio.sleep(0.1)

            papers = result.get("papers", [])
            email_draft = result.get("email_body", "")

            yield sse("done", {
                "papers": [
                    {
                        "title": p.get("title", ""),
                        "url": p.get("url", ""),
                        "abstract": p.get("abstract", ""),
                        "year": p.get("year", ""),
                        "source": p.get("source", ""),
                    }
                    for p in papers[:15]
                ],
                "email_draft": email_draft,
            })

        except Exception as exc:
            yield sse("error", {"error": str(exc)})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

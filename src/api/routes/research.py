import json
import asyncio
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from src.modules.professor_scout.research_pipeline import ResearchPipeline
from src.modules.professor_scout.generator.email_writer import generate_email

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
    """Returns papers only — no LLM call. Email is generated separately on demand."""
    async def event_generator():
        def sse(event: str, data: dict) -> str:
            return f"event: {event}\ndata: {json.dumps(data)}\n\n"

        try:
            yield sse("progress", {"message": f"🔍 Searching papers for {name}…"})
            await asyncio.sleep(0.1)

            pipeline = ResearchPipeline()
            yield sse("progress", {"message": "📚 Fetching from ArXiv, DBLP, OpenAlex…"})

            result = await pipeline.run(
                professor_name=name,
                institution=institution,
                candidate_profile=profile or "",
                lang=lang,
                gender=gender,
                email=email or "",
                skip_email=True,   # no LLM call here
            )

            papers = result.get("papers", [])
            # Store context needed for email generation
            context = {
                "professor_name": name,
                "institution": institution,
                "gender": gender,
                "lang": lang,
                "profile": profile,
                "overlap": result.get("overlap", {}),
                "salutation": result.get("salutation", ""),
            }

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
                "email_context": context,
            })

        except Exception as exc:
            yield sse("error", {"error": str(exc)})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/api/email/generate")
async def generate_email_endpoint(request: Request):
    """Explicit LLM call — only when user clicks 'Generate Email Draft'."""
    body = await request.json()
    try:
        pipeline = ResearchPipeline()
        result = await pipeline.run(
            professor_name=body.get("professor_name", ""),
            institution=body.get("institution", ""),
            candidate_profile=body.get("profile", ""),
            lang=body.get("lang", "fr"),
            gender=body.get("gender", "M"),
            email="",
            skip_email=False,
        )
        return {
            "email_draft": result.get("email_body", ""),
            "subject": result.get("email_subject", ""),
        }
    except Exception as e:
        return {"email_draft": f"Error: {e}", "subject": ""}

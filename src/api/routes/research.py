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


def _name_from_email(email: str) -> str:
    """
    first.last@example.com → 'First Last'
    su6i@example.com       → '' (not a real name)
    a123@example.org       → '' (not a real name)
    """
    local = email.split("@")[0] if "@" in email else email
    parts = [p for p in local.replace("_", ".").replace("-", ".").split(".") if p]

    # Heuristic: real name parts are alphabetic and at least 2 chars
    name_parts = [p.capitalize() for p in parts if p.isalpha() and len(p) >= 2]

    # Need at least 2 name parts (first + last) to be confident
    if len(name_parts) < 2:
        return ""
    return " ".join(name_parts)


def _institution_from_email(email: str) -> str:
    """dcu.ie → dcu  (used as institution hint)"""
    if "@" not in email:
        return ""
    domain = email.split("@")[1].lower()
    # Strip common TLDs to get institution abbreviation
    parts = domain.split(".")
    return parts[0] if parts else ""


@router.get("/api/research/stream")
async def research_stream(
    name: str = "",
    institution: str = "",
    email: str = "",
    gender: str = "M",
    lang: str = "fr",
    profile: str = "",
    keywords: str = "",
):
    """Returns papers only — no LLM call. Email is generated separately on demand."""

    # Auto-fill name from email if empty
    resolved_name = name.strip() or _name_from_email(email)
    resolved_inst = institution.strip() or _institution_from_email(email)

    async def event_generator():
        def sse(event: str, data: dict) -> str:
            return f"event: {event}\ndata: {json.dumps(data)}\n\n"

        if not resolved_name:
            yield sse("error", {"error": "Please enter the professor's full name. The email address doesn't contain a recognizable name (e.g. j.smith → unclear, enter 'John Smith' instead)."})
            return

        try:
            yield sse("progress", {"message": f"🔍 Searching papers for {resolved_name}…"})
            await asyncio.sleep(0.1)

            pipeline = ResearchPipeline()
            yield sse("progress", {"message": "📚 Fetching from ArXiv, DBLP, OpenAlex…"})

            result = await pipeline.run(
                professor_name=resolved_name,
                institution=resolved_inst,
                candidate_profile=profile or "",
                lang=lang,
                gender=gender,
                email=email or "",
                skip_email=True,
            )

            papers = result.get("papers", [])
            context = {
                "professor_name": resolved_name,
                "institution": resolved_inst,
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

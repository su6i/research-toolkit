from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


@router.get("/batch", response_class=HTMLResponse)
async def batch_page(request: Request):
    return templates.TemplateResponse(request, "coming_soon.html", {
        "active": "batch",
        "page_title": "Batch Research",
        "description": "Run research on multiple professors at once and export results.",
    })


@router.get("/clips", response_class=HTMLResponse)
async def clips_page(request: Request):
    return templates.TemplateResponse(request, "coming_soon.html", {
        "active": "clips",
        "page_title": "Clips",
        "description": "Save and organize interesting paper excerpts and professor notes.",
    })


from fastapi.responses import JSONResponse
from src.core import token_tracker

@router.get("/api/tokens")
async def get_tokens():
    return JSONResponse(token_tracker.get_stats())

@router.post("/api/tokens/reset")
async def reset_tokens():
    token_tracker.reset()
    return {"ok": True}

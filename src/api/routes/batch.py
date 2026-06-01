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

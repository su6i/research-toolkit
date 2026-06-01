from fastapi import FastAPI, Body, HTTPException
from pydantic import BaseModel
from src.modules.clipping_service.storage import ClipStorage
import uvicorn
import threading

app = FastAPI()
storage = ClipStorage()

class ClipRequest(BaseModel):
    content: str
    url: str = ""
    title: str = ""

@app.post("/clip")
async def add_clip(clip: ClipRequest):
    path = storage.save_clip(clip.content, clip.url, clip.title)
    return {"status": "success", "path": path, "project": storage.get_active_project()}

@app.get("/project/active")
async def get_active_project():
    return {"active_project": storage.get_active_project()}

@app.post("/project/set")
async def set_active_project(name: str = Body(..., embed=True)):
    storage.set_active_project(name)
    return {"status": "success", "active_project": name}

def start_server(port=8000):
    uvicorn.run(app, host="127.0.0.1", port=port)

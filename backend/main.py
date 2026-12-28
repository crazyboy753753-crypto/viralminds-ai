"""VIRALMIND AI — FastAPI entry point.

Run:  uvicorn backend.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import BASE_DIR, FRONTEND_DIR, MEDIA_DIR, settings
from .db import init_db
from .routers import accounts, analytics, auth, chat, content, dna, profile, studio, voice, workflow

VERSION = "3.1.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    from . import scheduler

    scheduler.start()
    yield
    scheduler.stop()


app = FastAPI(title="VIRALMIND AI", version=VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.app_base_url] if settings.app_base_url else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(accounts.router)
app.include_router(content.router)
app.include_router(workflow.router)
app.include_router(voice.router)
app.include_router(dna.router)
app.include_router(chat.router)
app.include_router(studio.router)
app.include_router(analytics.router)

app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")


@app.get("/api/version")
def version():
    return {"version": VERSION, "capabilities": settings.capabilities()}


@app.get("/health")
def health():
    return {"ok": True, "version": VERSION}


# ── Frontend (single-page app) ──────────────────────────────────────────────
# Explicit routes + a catch-all so ANY path (/, /frontend/index.html, a typo…)
# still lands on the app instead of a bare "Not Found".
INDEX_HTML = FRONTEND_DIR / "index.html"


@app.get("/")
def root_index():
    return FileResponse(str(INDEX_HTML))


@app.get("/styles.css")
def root_styles():
    return FileResponse(str(FRONTEND_DIR / "styles.css"))


@app.get("/app.js")
def root_appjs():
    return FileResponse(str(FRONTEND_DIR / "app.js"))


@app.get("/{full_path:path}")
def spa_fallback(full_path: str):
    if full_path.startswith(("api/", "media/", "docs", "redoc", "openapi.json")):
        raise HTTPException(404, "Not Found")
    # serve a real file if it exists (e.g. favicon or an image), else the app shell
    try:
        candidate = (FRONTEND_DIR / full_path).resolve()
        if str(candidate).startswith(str(FRONTEND_DIR.resolve())) and candidate.is_file():
            return FileResponse(str(candidate))
    except Exception:
        pass
    return FileResponse(str(INDEX_HTML))

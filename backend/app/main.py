"""Practice Desk FastAPI application entrypoint."""

from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import admin_test, auth, chat, citations, clients, documents, extraction, firms, health
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.services import storage as storage_service

settings = get_settings()
STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    setup_logging()
    if settings.STORAGE_BACKEND == "local":
        storage_service.storage_root()
    worker_thread = None
    if settings.EMBEDDED_WORKER:
        from app.workers import runner

        worker_thread = threading.Thread(
            target=runner.run_forever,
            kwargs={"worker_id": settings.WORKER_ID or "embedded-worker", "install_signal_handlers": False},
            name="embedded-worker",
            daemon=True,
        )
        worker_thread.start()
    yield
    if worker_thread is not None:
        from app.workers import runner

        runner.stop()
        worker_thread.join(timeout=10)


app = FastAPI(title="Practice Desk", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(firms.router)
app.include_router(clients.router)
app.include_router(documents.router)
app.include_router(extraction.router)
app.include_router(chat.router)
app.include_router(citations.router)
app.include_router(admin_test.router)


@app.get("/api")
def api_root() -> dict:
    return {"name": "Practice Desk API", "version": "0.1.0"}


# Serve SPA if built into app/static
if STATIC_DIR.is_dir() and (STATIC_DIR / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str):
        from fastapi import HTTPException

        if full_path.startswith("api"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = STATIC_DIR / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(STATIC_DIR / "index.html")

"""App entry point. Run from the backend/ folder:  uvicorn app.main:app --port 8000

IMPORTANT: run ONE worker and ONE replica. Live room state is kept in memory.
"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config, db
from .api import admin, export, health, join
from .rooms.manager import manager
from .rooms.recovery import recover_rooms
from .ws.endpoint import router as ws_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("quiz")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if config.TOKEN_SECRET == "dev-only-change-me" or config.ADMIN_PASSWORD == "admin":
        log.warning("Using default TOKEN_SECRET / ADMIN_PASSWORD. Set real values before deploying.")
    await db.init_pool()
    await recover_rooms(db.pool, manager)
    yield
    await db.close_pool()


app = FastAPI(title="Quiz Platform", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1000)
for r in (join.router, admin.router, export.router, health.router, ws_router):
    app.include_router(r)

# Serve the built React app (copied to app/static by the Dockerfile).
STATIC = Path(__file__).parent / "static"
if STATIC.exists():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        candidate = (STATIC / path).resolve()
        if path and candidate.is_file() and STATIC.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})

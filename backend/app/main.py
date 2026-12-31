"""App entry point. Run from the backend/ folder:
    uvicorn app.main:app --port 8000 --workers 1 --ws-max-size 4096

IMPORTANT: run ONE worker and ONE replica. Live room state is kept in memory.
--ws-max-size caps a single WebSocket message at 4 KB (our messages are under 300 bytes),
so one abusive client cannot slow the whole event down with oversized frames. The HTTP side
of the same protection is the middleware below, which rejects large request bodies.
"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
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
    if config.SECRETS_ARE_WEAK:
        if config.ALLOW_DEV_DEFAULTS:
            log.warning(
                "Starting with a missing or short TOKEN_SECRET and/or ADMIN_PASSWORD because "
                "ALLOW_DEV_DEFAULTS=1 is set. This must NEVER be set in a real deployment."
            )
        else:
            raise SystemExit(
                f"Refusing to start: TOKEN_SECRET must be at least {config.MIN_TOKEN_SECRET_LEN} "
                f"characters and ADMIN_PASSWORD at least {config.MIN_ADMIN_PASSWORD_LEN}. Set "
                "both as real secrets before starting the server (generate TOKEN_SECRET with "
                "`openssl rand -hex 32`). For local development only, set ALLOW_DEV_DEFAULTS=1 "
                "instead of real secrets."
            )
    await db.init_pool()
    await recover_rooms(db.pool, manager)
    yield
    await db.close_pool()


app = FastAPI(title="Quiz Platform", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    """Reject oversized request bodies before they reach a route (see config.MAX_HTTP_BODY_BYTES).

    The Content-Length check alone is not enough: a request sent with chunked transfer encoding
    declares no length at all, so it would sail straight past this check and let an attacker
    stream an unbounded body at the server (measured, against an earlier version of this
    middleware, to push memory usage from ~66 MB to ~467 MB with a single 100 MB request to an
    endpoint that needs no login). None of our real endpoints have any legitimate reason to
    send a chunked request, so we simply refuse the whole class of request outright.
    """
    if "chunked" in request.headers.get("transfer-encoding", "").lower():
        return JSONResponse({"detail": "Chunked request bodies are not accepted"}, status_code=411)
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > config.MAX_HTTP_BODY_BYTES:
        return JSONResponse({"detail": "Request body too large"}, status_code=413)
    return await call_next(request)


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

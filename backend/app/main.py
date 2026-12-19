import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from livekit import api
from pymongo.errors import PyMongoError

from app.core.config import cfg
from app.core.database import client, db, init_db
from app.core.security import init_firebase
from app.core.tracing import TraceHTTP, configure
from app.routes import admin, agent, chat, meetings, users, webhooks
from app.services.livekit_service import livekit
from app.services.meeting_service import reconcile
from app.websocket.manager import tasks

log = logging.getLogger("hellobuddy")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("uvicorn.access").disabled = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    if len(cfg.livekit_api_secret) < 32:
        raise RuntimeError("Set LIVEKIT_API_SECRET to at least 32 characters")
    if len(cfg.internal_service_token) < 32:
        raise RuntimeError("Set INTERNAL_SERVICE_TOKEN to at least 32 characters")
    if cfg.app_env == "production" and (
        not cfg.frontend_url.startswith("https://")
        or not cfg.livekit_public_url.startswith("wss://")
    ):
        raise RuntimeError("Production requires HTTPS frontend and WSS LiveKit URLs")
    init_firebase()
    for n in range(10):
        try:
            await init_db()
            break
        except PyMongoError:
            if n == 9:
                raise
            await asyncio.sleep(2)
    telemetry = configure("hellobuddy-api")
    worker = asyncio.create_task(reconcile())
    yield
    for task in [worker, *tasks]:
        task.cancel()
    await asyncio.gather(worker, *tasks, return_exceptions=True)
    await client.close()
    await asyncio.to_thread(telemetry.force_flush, 3000)


app = FastAPI(
    title="HelloBuddy",
    lifespan=lifespan,
    docs_url="/docs" if cfg.app_env == "development" else None,
    redoc_url=None,
    openapi_url="/openapi.json" if cfg.app_env == "development" else None,
)


@app.middleware("http")
async def response_security(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=[cfg.frontend_url],
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type", "Authorization"],
)
app.add_middleware(TraceHTTP)
for router in (
    admin.router,
    users.router,
    meetings.router,
    agent.router,
    chat.router,
    webhooks.router,
):
    app.include_router(router, prefix="/api/v1")


@app.exception_handler(PyMongoError)
async def mongo_error(_, exc):
    log.error('{"event":"database_unavailable"}')
    return JSONResponse(
        {"detail": "Storage unavailable. Please retry."}, status_code=503
    )


@app.exception_handler(api.TwirpError)
async def lk_error(_, exc):
    log.warning('{"event":"livekit_unavailable"}')
    return JSONResponse(
        {"detail": "Video service unavailable. Please retry."}, status_code=503
    )


@app.get("/api/v1/health")
async def health():
    return {"ok": True}


@app.get("/api/v1/ready")
async def ready():
    try:
        async with asyncio.timeout(5):
            await db.command("ping")
            async with livekit() as lk:
                await lk.room.list_rooms(api.ListRoomsRequest())
    except Exception:
        raise HTTPException(503, "Services starting")
    return {"ready": True}

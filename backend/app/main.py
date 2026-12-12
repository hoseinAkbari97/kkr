"""FastAPI entrypoint: health, authentication, learning engines."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text

from app.api.auth import router as auth_router
from app.api.analytics import router as analytics_router
from app.api.curriculum import router as curriculum_router
from app.api.drills import router as drills_router
from app.api.media import router as media_router
from app.api.mistakes import router as mistakes_router
from app.api.webhooks import router as webhooks_router
from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=3,
        socket_timeout=3,
    )
    try:
        yield
    finally:
        await app.state.redis.aclose()
        # Tests (and reloaders) can enter the lifespan more than once; clearing
        # the attribute prevents a closed client from being reused by a later
        # event loop.
        app.state.redis = None
        await engine.dispose()


app = FastAPI(
    title=f"{settings.app_name} API",
    version="0.4.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(curriculum_router)
app.include_router(media_router)
app.include_router(mistakes_router)
app.include_router(drills_router)
app.include_router(analytics_router)
app.include_router(webhooks_router)


@app.get("/health", tags=["infrastructure"])
async def health(request: Request) -> JSONResponse:
    """Report readiness of the datastores this service depends on."""
    checks: dict[str, str] = {}
    errors: dict[str, str] = {}

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:  # pragma: no cover - depends on live infra
        checks["database"] = "error"
        errors["database"] = str(exc)

    try:
        if await request.app.state.redis.ping():
            checks["redis"] = "ok"
        else:  # pragma: no cover - redis always answers PONG or raises
            checks["redis"] = "error"
    except Exception as exc:  # pragma: no cover - depends on live infra
        checks["redis"] = "error"
        errors["redis"] = str(exc)

    healthy = all(value == "ok" for value in checks.values())
    payload: dict = {
        "status": "ok" if healthy else "degraded",
        "service": settings.app_name,
        "environment": settings.environment,
        "checks": checks,
    }
    if errors:
        payload["errors"] = errors
    return JSONResponse(payload, status_code=200 if healthy else 503)

"""Redis dependency helpers shared by routers and workers."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Request
from redis.asyncio import Redis

from app.core.config import settings


async def get_redis(request: Request) -> AsyncIterator[Redis]:
    """Yield the app-wide Redis client, or a short-lived one outside lifespan.

    ``httpx.ASGITransport`` (used by the test suite) does not run FastAPI's
    lifespan, so ``app.state.redis`` can be missing. In that case a client is
    created for the request and closed afterwards; production always reuses the
    shared connection pool created in ``app.main.lifespan``.
    """
    shared = getattr(request.app.state, "redis", None)
    if shared is not None:
        yield shared
        return

    client = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=3,
        socket_timeout=3,
    )
    try:
        yield client
    finally:
        await client.aclose()

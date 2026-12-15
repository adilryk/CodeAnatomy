"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import RequestResponseEndpoint

from app.api import chat, export, health, repos, usage, viva
from app.config import Settings, get_settings
from app.core.db import make_engine, make_sessionmaker
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging, get_logger
from app.core.redis import make_redis
from app.deps import Services, build_llm
from app.retrieval.hybrid import HybridRetriever
from app.security.ratelimit import RateLimiter

API_PREFIX = "/api/v1"
log = get_logger(__name__)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


async def build_services(settings: Settings) -> Services:
    engine = make_engine(settings.database_url)
    sessions = make_sessionmaker(engine)
    redis = make_redis(settings.redis_url)
    http = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0))
    arq_pool = None
    if not settings.index_inline:
        from arq import create_pool
        from arq.connections import RedisSettings

        arq_pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
    return Services(
        settings=settings,
        engine=engine,
        sessions=sessions,
        redis=redis,
        http=http,
        llm=build_llm(settings, sessions),
        retriever=HybridRetriever(sessions),
        limiter=RateLimiter(redis),
        arq=arq_pool,
    )


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        svc = services or await build_services(settings)
        app.state.services = svc
        log.info("api_started", env=settings.app_env, offline_llm=svc.llm.is_offline)
        yield
        if services is None:
            await svc.http.aclose()
            await svc.redis.aclose()
            if svc.arq is not None:
                await svc.arq.aclose()
            await svc.engine.dispose()

    app = FastAPI(
        title="CodeAnatomy API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=f"{API_PREFIX}/docs",
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Client-Id",
            "X-LLM-Api-Key",
            "X-LLM-Model",
        ],
        expose_headers=["Retry-After", "Content-Disposition"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        return response

    install_error_handlers(app)
    for module in (health, repos, chat, viva, export, usage):
        app.include_router(module.router, prefix=API_PREFIX)
    return app


app = create_app()

"""arq worker: `uv run arq app.workers.arq_worker.WorkerSettings`."""

from __future__ import annotations

from typing import Any, ClassVar

import httpx
from arq.connections import RedisSettings

from app.config import get_settings
from app.core.db import make_engine, make_sessionmaker
from app.core.logging import configure_logging
from app.core.winloop import use_selector_loop_on_windows
from app.deps import build_llm, index_embedder
from app.indexing.pipeline import IndexDeps
from app.workers.tasks import index_snapshot_task

use_selector_loop_on_windows()
settings = get_settings()


async def startup(ctx: dict[str, Any]) -> None:
    configure_logging(settings.log_level)
    engine = make_engine(settings.database_url)
    sessions = make_sessionmaker(engine)
    http = httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0))
    llm = build_llm(settings, sessions)
    embedder = index_embedder(settings)
    ctx["engine"], ctx["http"] = engine, http
    ctx["index_deps"] = IndexDeps(settings, sessions, embedder, llm, http)


async def shutdown(ctx: dict[str, Any]) -> None:
    await ctx["http"].aclose()
    await ctx["engine"].dispose()


class WorkerSettings:
    functions: ClassVar[list[Any]] = [index_snapshot_task]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    job_timeout = settings.index_timeout_s + 60
    max_jobs = 2
    keep_result = 3600

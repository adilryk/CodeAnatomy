"""Integration fixtures: real Postgres (+pgvector) and Redis.

Set TEST_DATABASE_URL / TEST_REDIS_URL (CI uses service containers). Tests are skipped
when the services are unreachable. The LLM always runs offline or scripted – never real.
"""

from __future__ import annotations

import io
import os
import tarfile
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text

from app.config import Settings
from app.core.db import make_engine, make_sessionmaker
from app.core.redis import make_redis
from app.deps import Services, build_llm
from app.indexing.embedder import HashEmbedder
from app.indexing.pipeline import IndexDeps, index_snapshot
from app.ingestion.extract import load_directory
from app.main import create_app
from app.models import Repo, Snapshot
from app.retrieval.hybrid import HybridRetriever
from app.security.limits import IngestLimits
from app.security.ratelimit import RateLimiter
from tests.conftest import REPOS

DB_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://codeviva:codeviva@localhost:5432/codeviva_test"
)
REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")
pytestmark = pytest.mark.integration


def fixture_tarball(name: str) -> bytes:
    buf = io.BytesIO()
    root = REPOS / name
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for p in sorted(root.rglob("*")):
            if p.is_file():
                tar.add(p, arcname=f"owner-{name}-abc1234/{p.relative_to(root).as_posix()}")
    return buf.getvalue()


def github_mock() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        parts = request.url.path.strip("/").split("/")
        if parts[:1] != ["repos"] or len(parts) < 3:
            return httpx.Response(404)
        owner, name = parts[1], parts[2]
        if not (REPOS / name).is_dir():
            return httpx.Response(404, json={"message": "Not Found"})
        if len(parts) == 3:
            return httpx.Response(
                200,
                json={
                    "name": name,
                    "owner": {"login": owner},
                    "default_branch": "main",
                    "private": False,
                    "size": 10,
                },
            )
        if parts[3] == "commits":
            return httpx.Response(200, text=f"{abs(hash(name)):040x}"[:40])
        if parts[3] == "tarball":
            return httpx.Response(200, content=fixture_tarball(name))
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def _settings(**kw: object) -> Settings:
    base = dict(
        database_url=DB_URL,
        redis_url=REDIS_URL,
        llm_model="offline",
        embedding_model="hash",
        index_inline=True,
        demo_repo_url="https://github.com/owner/flask_app",
        demo_repo_ref="",
    )
    base.update(kw)
    return Settings(**base)  # type: ignore[arg-type]


@pytest_asyncio.fixture(scope="session")
async def db_ready() -> AsyncIterator[None]:
    engine = make_engine(DB_URL)
    try:
        async with engine.begin() as conn:
            await conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"Postgres not available: {exc}")
    await engine.dispose()
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(Path(__file__).parents[2] / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).parents[2] / "migrations"))
    cfg.set_main_option("sqlalchemy.url", DB_URL)
    import asyncio

    await asyncio.to_thread(command.upgrade, cfg, "head")
    yield


@pytest_asyncio.fixture(scope="session")
async def services(db_ready: None) -> AsyncIterator[Services]:
    settings = _settings()
    engine = make_engine(settings.database_url)
    sessions = make_sessionmaker(engine)
    redis = make_redis(settings.redis_url)
    try:
        await redis.ping()
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"Redis not available: {exc}")
    await redis.flushdb()
    http = httpx.AsyncClient(transport=github_mock())
    svc = Services(
        settings,
        engine,
        sessions,
        redis,
        http,
        build_llm(settings, sessions),
        HybridRetriever(sessions),
        RateLimiter(redis),
        None,
    )
    yield svc
    await http.aclose()
    await redis.aclose()
    await engine.dispose()


async def index_fixture(svc: Services, name: str) -> uuid.UUID:
    async with svc.sessions() as s:
        repo = Repo(owner="fixtures", name=f"{name}-{uuid.uuid4().hex[:6]}", visibility="public")
        s.add(repo)
        await s.flush()
        snap = Snapshot(
            repo_id=repo.id,
            ref="main",
            commit_sha=uuid.uuid4().hex + "00000000",
            status="queued",
            stats_json={},
        )
        s.add(snap)
        await s.commit()
        sid = snap.id

    async def loader(_snap: Snapshot, _repo: Repo):  # type: ignore[no-untyped-def]
        return load_directory(str(REPOS / name), IngestLimits())

    deps = IndexDeps(
        svc.settings, svc.sessions, HashEmbedder(svc.settings.embedding_dim), svc.llm, svc.http
    )
    await index_snapshot(sid, deps, source=loader)
    return sid


@pytest_asyncio.fixture(scope="session")
async def flask_snapshot(services: Services) -> uuid.UUID:
    return await index_fixture(services, "flask_app")


@pytest_asyncio.fixture(scope="session")
async def ts_snapshot(services: Services) -> uuid.UUID:
    return await index_fixture(services, "ts_express")


@pytest_asyncio.fixture(scope="session")
async def mixed_snapshot(services: Services) -> uuid.UUID:
    return await index_fixture(services, "mixed")


@pytest_asyncio.fixture
async def client(services: Services) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(services.settings, services)
    app.state.services = services
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test/api/v1",
        headers={"X-Client-Id": f"test-{uuid.uuid4().hex[:12]}"},
    ) as c:
        yield c

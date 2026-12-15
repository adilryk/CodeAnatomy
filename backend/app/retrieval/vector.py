"""Vector search over pgvector (HNSW, cosine)."""

from __future__ import annotations

import uuid
from typing import Protocol

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.retrieval.fts import TEST_PATH_RE


class VectorStore(Protocol):
    async def search(
        self,
        session: AsyncSession,
        snapshot_id: uuid.UUID,
        embedding: list[float],
        k: int,
        exclude_tests: bool = False,
    ) -> list[int]: ...


def to_pgvector(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


class PgVectorStore:
    async def search(
        self,
        session: AsyncSession,
        snapshot_id: uuid.UUID,
        embedding: list[float],
        k: int,
        exclude_tests: bool = False,
    ) -> list[int]:
        await session.execute(text("SET LOCAL hnsw.ef_search = 100"))
        rows = await session.execute(
            text(
                "SELECT id FROM chunks WHERE snapshot_id = :sid AND embedding IS NOT NULL "
                "AND (NOT :exclude_tests OR path !~* :test_re) "
                "ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k"
            ),
            {
                "sid": snapshot_id,
                "q": to_pgvector(embedding),
                "k": k,
                "test_re": TEST_PATH_RE,
                "exclude_tests": exclude_tests,
            },
        )
        return [r[0] for r in rows]

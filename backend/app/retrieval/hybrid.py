"""Hybrid retrieval: vector + FTS → Reciprocal Rank Fusion → graph expansion → token cap."""

from __future__ import annotations

import asyncio
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.indexing.embedder import Embedder
from app.retrieval.fts import TEST_PATH_RE, KeywordStore, PostgresFTS, mentions_tests, query_terms
from app.retrieval.graph_expand import expand
from app.retrieval.types import RetrievedChunk
from app.retrieval.vector import PgVectorStore, VectorStore

RRF_K = 60
CANDIDATES = 30
FUSED_TOP = 12
MAX_CONTEXT_TOKENS = 12_000
_PATHISH = re.compile(r"[\w./-]+\.(?:py|js|jsx|ts|tsx|java|go|c|cc|cpp|h|hpp|md|json|ya?ml|toml)\b")
_IDENT = re.compile(r"`([^`]+)`|\b([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\b")


def rrf(rankings: Sequence[Sequence[int]], k: int = RRF_K) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion: score(d) = Σ 1 / (k + rank_i(d)), rank starting at 1."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, doc in enumerate(ranking, start=1):
            scores[doc] = scores.get(doc, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


def mentioned_names(question: str) -> tuple[list[str], list[str]]:
    paths = _PATHISH.findall(question)
    names: list[str] = []
    for m in _IDENT.finditer(_PATHISH.sub(" ", question)):
        word = (m.group(1) or m.group(2) or "").strip("()")
        if not word or word.lower() in {"the", "a", "and", "of"}:
            continue
        last = word.rstrip(".").split(".")[-1]
        # likely identifiers: backticked, CamelCase, snake_case, dotted, or call syntax
        if (
            m.group(1)
            or "_" in word
            or ("." in word and not word.endswith("."))
            or re.search(r"[a-z][A-Z]", word)
        ):
            names.append(last)
    return paths, list(dict.fromkeys(names))


def cap_tokens(
    chunks: list[RetrievedChunk], limit: int = MAX_CONTEXT_TOKENS
) -> list[RetrievedChunk]:
    out: list[RetrievedChunk] = []
    total = 0
    for c in chunks:
        if total + c.tokens > limit and out:
            continue
        out.append(c)
        total += c.tokens
    return out


@dataclass
class RetrievalResult:
    chunks: list[RetrievedChunk]
    fused_ids: list[int]


class HybridRetriever:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        vector: VectorStore | None = None,
        keyword: KeywordStore | None = None,
    ) -> None:
        self._sessions = sessions
        self.vector = vector or PgVectorStore()
        self.keyword = keyword or PostgresFTS()

    async def _boost(
        self, s: AsyncSession, sid: uuid.UUID, question: str, exclude_tests: bool = False
    ) -> list[int]:
        paths, names = mentioned_names(question)
        if not paths and not names:
            return []
        # an explicitly named file is never filtered; test files lose only symbol-name matches
        rows = await s.execute(
            text(
                "SELECT c.id FROM chunks c LEFT JOIN symbols y ON y.id = c.symbol_id "
                "WHERE c.snapshot_id = :sid AND ("
                "  (y.name = ANY(:names)) OR (c.path = ANY(:paths)) OR "
                "  EXISTS (SELECT 1 FROM unnest(CAST(:paths AS text[])) p WHERE c.path LIKE '%' || p)"
                ") AND (NOT :exclude_tests OR c.path = ANY(:paths) OR c.path !~* :test_re) "
                "ORDER BY (y.name = ANY(:names)) DESC NULLS LAST, c.start_line LIMIT 10"
            ),
            {
                "sid": sid,
                "names": names or [""],
                "paths": paths or [""],
                "test_re": TEST_PATH_RE,
                "exclude_tests": exclude_tests,
            },
        )
        return [r[0] for r in rows]

    async def _vector(
        self, sid: uuid.UUID, emb: list[float] | None, k: int, exclude_tests: bool
    ) -> list[int]:
        if emb is None:
            return []
        async with self._sessions() as s, s.begin():
            return await self.vector.search(s, sid, emb, k, exclude_tests=exclude_tests)

    async def _keyword(
        self, sid: uuid.UUID, question: str, k: int, exclude_tests: bool
    ) -> list[int]:
        async with self._sessions() as s:
            return await self.keyword.search(s, sid, question, k, exclude_tests=exclude_tests)

    async def retrieve(
        self,
        snapshot_id: uuid.UUID,
        question: str,
        embedder: Embedder | None,
        top_k: int = 8,
        expand_graph: bool = True,
        exclude: set[int] | None = None,
    ) -> RetrievalResult:
        emb = (await embedder.embed([question]))[0] if embedder is not None else None
        # implementation code first: test files only when the question is about tests
        no_tests = not mentions_tests(question)
        vec_ids, kw_ids = await asyncio.gather(
            self._vector(snapshot_id, emb, CANDIDATES, no_tests),
            self._keyword(snapshot_id, question, CANDIDATES, no_tests),
        )
        if no_tests and not vec_ids and not kw_ids:  # a repo that is (almost) only tests
            vec_ids, kw_ids = await asyncio.gather(
                self._vector(snapshot_id, emb, CANDIDATES, False),
                self._keyword(snapshot_id, question, CANDIDATES, False),
            )
        async with self._sessions() as s:
            boosted = await self._boost(s, snapshot_id, question, no_tests)
        rankings: list[list[int]] = [vec_ids, kw_ids]
        if boosted:
            rankings += [boosted, boosted]  # exact path/symbol mentions weigh double
        fused = [cid for cid, _ in rrf(rankings) if not exclude or cid not in exclude]
        top = fused[:FUSED_TOP]
        scores = dict(rrf(rankings))
        async with self._sessions() as s:
            chunks = await load_chunks(s, top)
            for c in chunks:
                c.score = scores.get(c.id, 0.0)
                c.source = "boost" if c.id in boosted else "hybrid"
            final = chunks[:top_k]
            if expand_graph and final:
                final += await expand(
                    s,
                    snapshot_id,
                    chunks[: min(len(chunks), FUSED_TOP)],
                    exclude={c.id for c in final},
                )
        return RetrievalResult(cap_tokens(final), fused)


async def load_chunks(s: AsyncSession, ids: Sequence[int]) -> list[RetrievedChunk]:
    if not ids:
        return []
    rows = await s.execute(
        text(
            "SELECT id, path, start_line, end_line, symbol_name, symbol_id, text, tokens "
            "FROM chunks WHERE id = ANY(:ids)"
        ),
        {"ids": list(ids)},
    )
    by_id = {
        r.id: RetrievedChunk(
            r.id, r.path, r.start_line, r.end_line, r.symbol_name, r.symbol_id, r.text, r.tokens
        )
        for r in rows
    }
    return [by_id[i] for i in ids if i in by_id]


__all__ = ["HybridRetriever", "RetrievalResult", "load_chunks", "query_terms", "rrf"]

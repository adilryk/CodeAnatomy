"""Keyword search with Postgres FTS ('simple' config over split identifiers)."""

from __future__ import annotations

import re
import uuid
from typing import Protocol

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.indexing.chunker import search_text

STOPWORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "of",
        "to",
        "in",
        "on",
        "for",
        "and",
        "or",
        "not",
        "with",
        "what",
        "how",
        "why",
        "when",
        "where",
        "which",
        "who",
        "does",
        "do",
        "did",
        "this",
        "that",
        "these",
        "those",
        "it",
        "its",
        "me",
        "my",
        "i",
        "you",
        "your",
        "we",
        "our",
        "can",
        "could",
        "would",
        "should",
        "explain",
        "show",
        "tell",
        "about",
        "from",
        "into",
        "by",
        "as",
        "at",
        "there",
        "here",
        "happens",
        "happen",
        "work",
        "works",
        "code",
        "file",
        "function",
        "functions",
        "method",
        "class",
        "please",
    ]
)
_SAFE = re.compile(r"^[a-z0-9_]+$")

# Postgres regex for test files; excluded unless the question is about tests.
TEST_PATH_RE = (
    r"(^|/)(tests?|__tests__|spec|specs|testdata|e2e)/|_test\.(go|py)$|(^|/)test_[^/]*\.py$|"
    r"\.(test|spec)\.[cm]?[jt]sx?$|Tests?\.java$|_test\.(c|cc|cpp)$|(^|/)conftest\.py$"
)
_TESTS_Q = re.compile(r"(?i)\b(tests?|testing|spec|specs|unit|mock|fixture|coverage|pytest|jest)\b")


def mentions_tests(question: str) -> bool:
    return bool(_TESTS_Q.search(question))


def query_terms(question: str, limit: int = 24) -> list[str]:
    terms: list[str] = []
    for tok in search_text(question).split():
        if tok in STOPWORDS or len(tok) < 2 or not _SAFE.match(tok) or tok in terms:
            continue
        terms.append(tok)
    return terms[:limit]


class KeywordStore(Protocol):
    async def search(
        self,
        session: AsyncSession,
        snapshot_id: uuid.UUID,
        question: str,
        k: int,
        exclude_tests: bool = False,
    ) -> list[int]: ...


class PostgresFTS:
    async def search(
        self,
        session: AsyncSession,
        snapshot_id: uuid.UUID,
        question: str,
        k: int,
        exclude_tests: bool = False,
    ) -> list[int]:
        terms = query_terms(question)
        if not terms:
            return []
        tsq = " | ".join(terms)
        rows = await session.execute(
            text(
                "SELECT id FROM chunks WHERE snapshot_id = :sid AND tsv @@ to_tsquery('simple', :q) "
                "AND (NOT :exclude_tests OR path !~* :test_re) "
                "ORDER BY ts_rank_cd(tsv, to_tsquery('simple', :q)) DESC, id LIMIT :k"
            ),
            {
                "sid": snapshot_id,
                "q": tsq,
                "k": k,
                "test_re": TEST_PATH_RE,
                "exclude_tests": exclude_tests,
            },
        )
        return [r[0] for r in rows]

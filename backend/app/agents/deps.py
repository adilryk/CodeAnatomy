"""Dependencies injected into agent nodes (never imported globally by nodes)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.indexing.embedder import Embedder
from app.llm.client import CallOptions, LLMClient
from app.retrieval.hybrid import HybridRetriever

PROMPTS = Path(__file__).parent / "prompts"


def load_prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")


@dataclass
class AgentDeps:
    sessions: async_sessionmaker[AsyncSession]
    llm: LLMClient
    retriever: HybridRetriever
    embedder: Embedder | None
    opts: CallOptions
    snapshot_id: uuid.UUID
    summary_md: str = ""
    top_k: int = 8

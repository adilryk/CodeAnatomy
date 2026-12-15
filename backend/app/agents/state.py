"""Agent state (docs/AGENT_GRAPH.md §State)."""

from __future__ import annotations

from typing import Any, Literal, TypedDict

from app.retrieval.types import RetrievedChunk

Intent = Literal["explain", "trace", "locate", "overview", "examine"]
Level = Literal["beginner", "viva"]


class Message(TypedDict):
    role: str
    content: str


class TraceStep(TypedDict):
    step: int
    depth: int
    symbol_id: int
    symbol: str
    qualified_name: str
    file: str
    start: int
    end: int
    calls: list[str]
    unresolved: list[str]


class ChatState(TypedDict, total=False):
    snapshot_id: str
    question: str
    history: list[Message]
    level: Level
    intent: Intent
    entry_symbol: str | None
    file_hints: list[str]
    retrieved: list[RetrievedChunk]
    trace: list[TraceStep]
    draft: str
    citations: list[dict[str, Any]]
    verified: bool
    retries: int
    feedback: str
    bad_citations: list[dict[str, Any]]
    low_confidence: bool
    llm_calls: int

"""Pydantic request/response schemas (docs/API_SPEC.md). ORM objects are never returned."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, bool] = Field(default_factory=dict)
    version: str = "0.1.0"


class RepoCreate(BaseModel):
    url: str = Field(min_length=10, max_length=300)
    ref: str | None = Field(default=None, max_length=255)


class SnapshotCreated(BaseModel):
    snapshot_id: uuid.UUID
    repo_id: uuid.UUID
    status: str


class SnapshotOut(BaseModel):
    id: uuid.UUID
    repo_id: uuid.UUID
    repo: str
    ref: str | None
    commit_sha: str
    status: str
    stage: str
    progress: int
    error: str | None
    error_code: str | None = None
    stats: dict[str, Any]
    created_at: datetime


class RepoOut(BaseModel):
    id: uuid.UUID
    owner: str
    name: str
    visibility: str
    default_branch: str | None
    snapshots: list[SnapshotOut]


class TreeEntry(BaseModel):
    path: str
    language: str | None
    loc: int


class FileOut(BaseModel):
    path: str
    language: str | None
    loc: int
    content: str


class SymbolOut(BaseModel):
    id: int
    name: str
    qualified_name: str
    kind: str
    path: str
    start_line: int
    end_line: int
    signature: str
    docstring: str | None
    callers: int
    callees: int


class SummaryOut(BaseModel):
    summary_md: str
    suggested_questions: list[str]


class ChatRequest(BaseModel):
    conversation_id: uuid.UUID | None = None
    message: str = Field(min_length=1, max_length=4000)
    level: Literal["beginner", "viva"] = "beginner"


class CitationOut(BaseModel):
    path: str
    start: int
    end: int


class MessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    citations: list[CitationOut]
    meta: dict[str, Any]
    feedback: int | None
    created_at: datetime


class ConversationOut(BaseModel):
    id: uuid.UUID
    snapshot_id: uuid.UUID
    messages: list[MessageOut]


class FeedbackIn(BaseModel):
    value: Literal[-1, 1]


class TraceRequest(BaseModel):
    entry_symbol: str = Field(min_length=1, max_length=300)
    depth: int = Field(default=6, ge=1, le=6)


class TraceStepOut(BaseModel):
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


class TraceOut(BaseModel):
    entry_symbol: str
    steps: list[TraceStepOut]


class VivaCreate(BaseModel):
    difficulty: Literal["basic", "standard", "hard"] = "standard"
    num_questions: Literal[5, 10, 15] = 5
    focus: str | None = Field(default=None, max_length=200)


class VivaQuestionOut(BaseModel):
    id: uuid.UUID
    position: int
    text: str
    category: str
    topic: str
    difficulty: str
    status: str
    user_answer: str | None = None
    score: float | None = None
    covered: list[str] | None = None
    missed: list[str] | None = None
    incorrect: list[str] | None = None
    feedback_md: str | None = None
    model_answer: str | None = None  # hidden until answered / skipped
    code_refs: list[str] | None = None  # hidden until answered / skipped


class WeakSpot(BaseModel):
    name: str
    score: float
    count: int


class VivaSessionOut(BaseModel):
    id: uuid.UUID
    snapshot_id: uuid.UUID
    difficulty: str
    status: str
    focus: str | None
    overall_score: float
    questions: list[VivaQuestionOut]
    weak_categories: list[WeakSpot]
    weak_topics: list[WeakSpot]


class VivaAnswerIn(BaseModel):
    question_id: uuid.UUID
    answer: str = Field(default="", max_length=8000)
    skip: bool = False


class UsageOut(BaseModel):
    used: int
    budget: int
    remaining: int
    resets_at: datetime
    offline_mode: bool
    kill_switch: bool


class DemoOut(BaseModel):
    url: str
    ref: str | None

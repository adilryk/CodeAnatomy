"""Chat over SSE + conversation history + answer feedback."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.agents.deps import AgentDeps
from app.agents.graph import run_chat
from app.agents.state import ChatState
from app.agents.state import Message as ChatMessage
from app.api.repos import get_snapshot
from app.core.errors import AppError
from app.core.logging import get_logger
from app.deps import OptionsDep, ServicesDep, SessionDep, UserDep, enforce
from app.models import Conversation, Message
from app.schemas import ChatRequest, CitationOut, ConversationOut, FeedbackIn, MessageOut

router = APIRouter(tags=["chat"])
log = get_logger(__name__)
HEARTBEAT_S = 15.0
CACHE_TTL_S = 24 * 3600


def sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def cache_key(snapshot_id: uuid.UUID, level: str, question: str) -> str:
    norm = " ".join(question.lower().split()).rstrip("?!. ")
    return f"ans:{snapshot_id}:{level}:{hashlib.sha256(norm.encode()).hexdigest()[:32]}"


def message_out(m: Message) -> MessageOut:
    return MessageOut(
        id=m.id,
        role=m.role,
        content=m.content,
        citations=[CitationOut(**c) for c in (m.citations_json or [])],
        meta=m.meta_json or {},
        feedback=m.feedback,
        created_at=m.created_at,
    )


@router.post("/snapshots/{snapshot_id}/chat")
async def chat(
    snapshot_id: uuid.UUID,
    body: ChatRequest,
    request: Request,
    svc: ServicesDep,
    session: SessionDep,
    user: UserDep,
    opts: OptionsDep,
) -> StreamingResponse:
    snap = await get_snapshot(session, snapshot_id, require_ready=True)
    await enforce(svc, user, "chat")
    await svc.llm.budget.check(user.id, byok=bool(opts.api_key))  # fail fast, before streaming

    if body.conversation_id:
        conv = await session.get(Conversation, body.conversation_id)
        if conv is None or conv.snapshot_id != snapshot_id or conv.user_id != user.id:
            raise AppError("not_found", "Conversation not found.")
    else:
        conv = Conversation(user_id=user.id, snapshot_id=snapshot_id)
        session.add(conv)
        await session.commit()
    history_rows = (
        (
            await session.execute(
                select(Message)
                .where(Message.conversation_id == conv.id)
                .order_by(Message.created_at.desc())
                .limit(6)
            )
        )
        .scalars()
        .all()
    )
    history: list[ChatMessage] = [
        {"role": m.role, "content": m.content} for m in reversed(history_rows)
    ]
    embed_model = (snap.stats_json or {}).get("embedding_model")
    deps = AgentDeps(
        svc.sessions,
        svc.llm,
        svc.retriever,
        svc.embedder_for(embed_model),
        opts,
        snapshot_id,
        summary_md=snap.summary_md or "",
        top_k=svc.settings.retrieval_top_k,
    )
    state: ChatState = {
        "snapshot_id": str(snapshot_id),
        "question": body.message,
        "history": history,
        "level": body.level,
        "retries": 0,
        "llm_calls": 0,
    }
    key = cache_key(snapshot_id, body.level, body.message)
    use_cache = not history and not opts.api_key
    conv_id = conv.id

    async def produce(queue: asyncio.Queue[tuple[str, dict[str, Any]] | None]) -> None:
        try:
            cached = await svc.redis.get(key) if use_cache else None
            if cached:
                payload = json.loads(cached)
                for ev, data in payload["events"]:
                    await queue.put((ev, data))
                final = payload["final"]
                final["cached"] = True
            else:
                events: list[tuple[str, dict[str, Any]]] = []
                final = {}
                async for ev, data in run_chat(deps, state):
                    if ev == "final":
                        final = data
                        continue
                    if ev == "retry":
                        events.clear()
                    events.append((ev, data))
                    await queue.put((ev, data))
                final = {
                    k: final.get(k)
                    for k in (
                        "draft",
                        "citations",
                        "low_confidence",
                        "bad_citations",
                        "intent",
                        "trace",
                        "llm_calls",
                    )
                }
                if not final.get("low_confidence") and use_cache:
                    await svc.redis.set(
                        key, json.dumps({"events": events, "final": final}), ex=CACHE_TTL_S
                    )
            msg_id = await persist(svc, conv_id, body.message, final)
            usage = await svc.llm.budget.usage(user.id)
            await queue.put(
                (
                    "done",
                    {
                        "message_id": str(msg_id),
                        "conversation_id": str(conv_id),
                        "content": final.get("draft") or "",
                        "citations": final.get("citations") or [],
                        "low_confidence": bool(final.get("low_confidence")),
                        "bad_citations": final.get("bad_citations") or [],
                        "intent": final.get("intent"),
                        "cached": bool(final.get("cached")),
                        "usage": {"used": usage.used, "budget": usage.budget},
                    },
                )
            )
        except AppError as exc:
            await queue.put(("error", {"code": exc.code, "message": exc.detail}))
        except Exception as exc:
            log.exception("chat_failed", error_type=type(exc).__name__)
            await queue.put(
                (
                    "error",
                    {
                        "code": "internal_error",
                        "message": "Something went wrong while answering. Please retry.",
                    },
                )
            )
        finally:
            await queue.put(None)

    async def stream() -> AsyncIterator[str]:
        queue: asyncio.Queue[tuple[str, dict[str, Any]] | None] = asyncio.Queue()
        task = asyncio.create_task(produce(queue))
        try:
            yield sse("meta", {"conversation_id": str(conv_id)})
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_S)
                except TimeoutError:
                    if await request.is_disconnected():
                        break
                    yield ": heartbeat\n\n"
                    continue
                if item is None:
                    break
                yield sse(*item)
        finally:
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def persist(
    svc: ServicesDep, conv_id: uuid.UUID, question: str, final: dict[str, Any]
) -> uuid.UUID:
    async with svc.sessions() as s:
        s.add(Message(conversation_id=conv_id, role="user", content=question))
        await s.flush()
        msg = Message(
            conversation_id=conv_id,
            role="assistant",
            content=final.get("draft") or "",
            citations_json=final.get("citations") or [],
            meta_json={
                "intent": final.get("intent"),
                "trace": final.get("trace") or [],
                "low_confidence": bool(final.get("low_confidence")),
                "bad_citations": final.get("bad_citations") or [],
            },
        )
        s.add(msg)
        await s.commit()
        return msg.id


@router.get("/conversations/{conversation_id}", response_model=ConversationOut)
async def get_conversation(
    conversation_id: uuid.UUID, session: SessionDep, user: UserDep
) -> ConversationOut:
    conv = await session.get(Conversation, conversation_id)
    if conv is None or conv.user_id != user.id:
        raise AppError("not_found", "Conversation not found.")
    msgs = (
        (
            await session.execute(
                select(Message)
                .where(Message.conversation_id == conv.id)
                .order_by(Message.created_at, Message.role.desc())
            )
        )
        .scalars()
        .all()
    )
    return ConversationOut(
        id=conv.id, snapshot_id=conv.snapshot_id, messages=[message_out(m) for m in msgs]
    )


@router.post("/messages/{message_id}/feedback", status_code=204)
async def feedback(
    message_id: uuid.UUID, body: FeedbackIn, session: SessionDep, user: UserDep
) -> None:
    msg = await session.get(Message, message_id)
    conv = await session.get(Conversation, msg.conversation_id) if msg else None
    if msg is None or conv is None or conv.user_id != user.id:
        raise AppError("not_found", "Message not found.")
    msg.feedback = body.value
    await session.commit()

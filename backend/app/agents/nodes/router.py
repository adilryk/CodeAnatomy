"""Router: classify intent + extract entry symbol / file hints (cheap model, JSON output)."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.agents.deps import AgentDeps, load_prompt
from app.agents.state import ChatState, Intent
from app.retrieval.hybrid import mentioned_names
from app.security.injection import UNTRUSTED_NOTICE

_TRACE = re.compile(
    r"(?i)\b(trace|flow|call (?:chain|graph|path)|what happens (?:when|if)|walk me through|"
    r"execution path|step by step|lifecycle)\b"
)
_LOCATE = re.compile(
    r"(?i)\b(where (?:is|are|do|does)|which file|find|locate|defined|declared|implemented)\b"
)
_OVERVIEW = re.compile(
    r"(?i)\b(overview|architecture|summar|high[- ]level|what (?:is|does) this (?:repo|project|code)|"
    r"main components|structure of|tech stack|explain (?:the|this) (?:repo|project|codebase))"
)


class RouterOutput(BaseModel):
    intent: Intent = "explain"
    entry_symbol: str | None = None
    file_hints: list[str] = Field(default_factory=list)


def heuristic_route(question: str) -> RouterOutput:
    paths, names = mentioned_names(question)
    if _OVERVIEW.search(question):
        intent: Intent = "overview"
    elif _TRACE.search(question):
        intent = "trace"
    elif _LOCATE.search(question):
        intent = "locate"
    else:
        intent = "explain"
    entry = names[0] if names else None
    if entry:
        # keep the qualifier the user typed (`Signer.sign`) so the tracer can pick the right class
        q = re.search(r"([A-Za-z_][\w.]*\." + re.escape(entry) + r")\b", question)
        if q:
            entry = q.group(1)
    return RouterOutput(intent=intent, entry_symbol=entry, file_hints=paths)


def parse_router_json(text: str) -> RouterOutput:
    raw = text[text.find("{") : text.rfind("}") + 1]
    data: dict[str, Any] = json.loads(raw)
    if data.get("intent") not in ("explain", "trace", "locate", "overview"):
        data["intent"] = "explain"
    return RouterOutput.model_validate(data)


async def router_node(state: ChatState, deps: AgentDeps) -> ChatState:
    question = state["question"]
    fallback = heuristic_route(question)
    messages = [
        {"role": "system", "content": load_prompt("router").format(notice=UNTRUSTED_NOTICE)},
        {"role": "user", "content": question},
    ]
    out = fallback
    calls = state.get("llm_calls", 0)
    if not deps.llm.is_offline or deps.opts.api_key:
        for _ in range(2):  # validate, retry once on parse failure
            res = await deps.llm.complete(
                "router",
                messages,
                deps.opts,
                cheap=True,
                temperature=0.0,
                max_tokens=150,
                json_mode=True,
                fallback=lambda: fallback.model_dump_json(),
            )
            calls += 1
            try:
                out = parse_router_json(res.text)
                break
            except (ValueError, ValidationError):
                messages.append({"role": "user", "content": "Reply with valid JSON only."})
    # a clear lexical trace request wins over a vague model answer
    if fallback.intent in ("trace", "overview") and out.intent == "explain":
        out.intent = fallback.intent
    return {
        "intent": out.intent,
        "entry_symbol": out.entry_symbol or fallback.entry_symbol,
        "file_hints": out.file_hints or fallback.file_hints,
        "llm_calls": calls,
    }

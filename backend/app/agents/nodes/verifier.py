"""Verifier: programmatic citation check (no LLM) + retry decision."""

from __future__ import annotations

from langgraph.config import get_stream_writer
from sqlalchemy import select

from app.agents.citations import parse_citations, verify_answer
from app.agents.deps import AgentDeps
from app.agents.state import ChatState
from app.models import File

MAX_RETRIES = 2


async def load_files(deps: AgentDeps, paths: set[str]) -> tuple[dict[str, list[str]], set[str]]:
    async with deps.sessions() as s:
        all_paths = set(
            (
                await s.execute(select(File.path).where(File.snapshot_id == deps.snapshot_id))
            ).scalars()
        )
        # also fetch unambiguous suffix matches so normalised paths can be checked
        wanted = {p for p in all_paths if p in paths or any(p.endswith("/" + q) for q in paths)}
        rows = (
            (
                await s.execute(
                    select(File.path, File.content).where(
                        File.snapshot_id == deps.snapshot_id, File.path.in_(wanted)
                    )
                )
            ).all()
            if wanted
            else []
        )
    return {p: c.split("\n") for p, c in rows}, all_paths


async def verifier_node(state: ChatState, deps: AgentDeps) -> ChatState:
    draft = state.get("draft", "")
    paths = {c.path.lstrip("./") for c in parse_citations(draft)}
    files, all_paths = await load_files(deps, paths)
    require = bool(state.get("retrieved"))
    res = verify_answer(draft, files, all_paths, require_citation=require)
    retries = state.get("retries", 0)
    if res.ok:
        return {
            "verified": True,
            "draft": res.text,
            "citations": [c.to_dict() for c in res.citations],
            "low_confidence": False,
        }
    if retries < MAX_RETRIES and state.get("llm_calls", 0) < 5:
        writer = get_stream_writer()
        writer(
            {
                "event": "retry",
                "data": {
                    "attempt": retries + 1,
                    "reason": "Some citations could not be verified; retrying.",
                },
            }
        )
        return {
            "verified": False,
            "retries": retries + 1,
            "feedback": "\n".join(f"- {p}" for p in res.problems),
            "bad_citations": [c.to_dict() for c in res.bad],
        }
    good = [c for c in res.citations if c not in res.bad]
    return {
        "verified": False,
        "draft": res.text,
        "low_confidence": True,
        "citations": [c.to_dict() for c in good],
        "bad_citations": [c.to_dict() for c in res.bad],
    }


def after_verify(state: ChatState) -> str:
    if state.get("verified") or state.get("low_confidence"):
        return "end"
    return "retry"

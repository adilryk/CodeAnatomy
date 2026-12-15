"""Retriever node: hybrid search + graph expansion (pure code, no LLM)."""

from __future__ import annotations

from app.agents.deps import AgentDeps
from app.agents.state import ChatState


async def retriever_node(state: ChatState, deps: AgentDeps) -> ChatState:
    query = state["question"]
    hints = [state.get("entry_symbol") or "", *state.get("file_hints", [])]
    query = " ".join([query, *[h for h in hints if h]])
    retries = state.get("retries", 0)
    exclude: set[int] = set()
    if retries and state.get("bad_citations"):
        # on retry, widen the net: more candidates, and drop chunks the verifier tripped on
        bad = {(b["path"], b["start"]) for b in state.get("bad_citations", [])}
        exclude = {c.id for c in state.get("retrieved", []) if (c.path, c.start_line) in bad}
    result = await deps.retriever.retrieve(
        deps.snapshot_id,
        query,
        deps.embedder,
        top_k=deps.top_k + 2 * retries,
        expand_graph=True,
        exclude=exclude,
    )
    return {"retrieved": result.chunks}

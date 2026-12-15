"""Chat graph (docs/AGENT_GRAPH.md):

START → router → retriever → (trace? tracer) → explainer → verifier
verifier --pass--> END · --fail & retries<2--> retriever · --fail & retries>=2--> END (low confidence)
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.deps import AgentDeps
from app.agents.nodes.explainer import explainer_node
from app.agents.nodes.retriever import retriever_node
from app.agents.nodes.router import router_node
from app.agents.nodes.tracer import tracer_node
from app.agents.nodes.verifier import after_verify, verifier_node
from app.agents.state import ChatState


def build_chat_graph(deps: AgentDeps) -> CompiledStateGraph:  # type: ignore[type-arg]
    async def router(state: ChatState) -> ChatState:
        return await router_node(state, deps)

    async def retriever(state: ChatState) -> ChatState:
        return await retriever_node(state, deps)

    async def tracer(state: ChatState) -> ChatState:
        return await tracer_node(state, deps)

    async def explainer(state: ChatState) -> ChatState:
        return await explainer_node(state, deps)

    async def verifier(state: ChatState) -> ChatState:
        return await verifier_node(state, deps)

    g = StateGraph(ChatState)
    g.add_node("router", router)
    g.add_node("retriever", retriever)
    g.add_node("tracer", tracer)
    g.add_node("explainer", explainer)
    g.add_node("verifier", verifier)
    g.add_edge(START, "router")
    g.add_edge("router", "retriever")
    g.add_conditional_edges(
        "retriever",
        lambda s: "tracer" if s.get("intent") == "trace" and not s.get("retries") else "explainer",
        {"tracer": "tracer", "explainer": "explainer"},
    )
    g.add_edge("tracer", "explainer")
    g.add_edge("explainer", "verifier")
    g.add_conditional_edges("verifier", after_verify, {"end": END, "retry": "retriever"})
    return g.compile()


async def run_chat(deps: AgentDeps, state: ChatState) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """Yield ("event", payload) for SSE, ending with ("final", state)."""
    graph = build_chat_graph(deps)
    final: dict[str, Any] = dict(state)
    async for mode, chunk in graph.astream(state, stream_mode=["custom", "values"]):
        payload: dict[str, Any] = chunk  # type: ignore[assignment]  # custom/values chunks are dicts
        if mode == "custom":
            yield str(payload["event"]), dict(payload["data"])
        elif mode == "values":
            final = dict(payload)
    yield "final", final

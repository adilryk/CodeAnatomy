"""Explainer: plain-English answer with [path:start-end] citations, streamed token by token."""

from __future__ import annotations

from langgraph.config import get_stream_writer

from app.agents.citations import parse_citations
from app.agents.deps import AgentDeps, load_prompt
from app.agents.nodes.examiner import clean_doc
from app.agents.state import ChatState, TraceStep
from app.indexing.chunker import IMPORT_LINE
from app.llm.client import LLMResult
from app.retrieval.types import RetrievedChunk
from app.security.injection import UNTRUSTED_NOTICE, wrap_repo_content, wrap_text

LEVEL_RULES = {
    "beginner": "- Level: BEGINNER. Explain like to a first-year student: plain words, one everyday "
    "analogy, define any jargon in a few words. Keep it under 250 words.",
    "viva": "- Level: VIVA-READY. Be precise: name patterns, data structures, complexity, error "
    "handling and trade-offs, as an examiner would expect. Keep it under 350 words.",
}
INTENT_HINTS = {
    "trace": "The user asked for an execution path. Narrate the TRACE steps in order as a numbered "
    "list (one step per traced function, citing each), then mention unresolved calls briefly.",
    "locate": "The user wants to know WHERE something lives. Lead with the file and line range, then "
    "a one-paragraph explanation.",
    "overview": "The user wants a repository overview. Use the REPO OVERVIEW plus the code context. "
    "Describe purpose, main flow and key files.",
    "explain": "Explain how the relevant code works, following the call order where it helps.",
}


def _trace_block(trace: list[TraceStep]) -> str:
    lines = []
    for s in trace:
        calls = ", ".join(c.split(".")[-1] for c in s["calls"]) or "nothing resolved"
        unres = f"; unresolved: {', '.join(s['unresolved'][:5])}" if s["unresolved"] else ""
        lines.append(
            f"{s['step']}. {'  ' * s['depth']}{s['qualified_name']} [{s['file']}:{s['start']}-{s['end']}]"
            f" calls: {calls}{unres}"
        )
    return "\n".join(lines)


def build_messages(state: ChatState, deps: AgentDeps) -> list[dict[str, str]]:
    level = state.get("level", "beginner")
    system = load_prompt("explainer").format(
        notice=UNTRUSTED_NOTICE, level_rules=LEVEL_RULES.get(level, LEVEL_RULES["beginner"])
    )
    parts = [f"TASK: {INTENT_HINTS.get(state.get('intent', 'explain'), INTENT_HINTS['explain'])}"]
    if state.get("intent") == "overview" and deps.summary_md:
        parts.append("REPO OVERVIEW:\n" + wrap_text("summary", deps.summary_md[:4000]))
    if state.get("trace"):
        parts.append("TRACE (deterministic, from the call graph):\n" + _trace_block(state["trace"]))
    parts.append(
        "CODE CONTEXT:\n" + (wrap_repo_content(state.get("retrieved", [])) or "(no code found)")
    )
    if state.get("feedback"):
        parts.append(
            "YOUR PREVIOUS DRAFT FAILED CITATION CHECKS — fix these problems:\n" + state["feedback"]
        )
    parts.append(f"QUESTION: {state['question']}")
    msgs: list[dict[str, str]] = [{"role": "system", "content": system}]
    for m in state.get("history", [])[-6:]:
        msgs.append({"role": m["role"], "content": m["content"][:2000]})
    msgs.append({"role": "user", "content": "\n\n".join(parts)})
    return msgs


def _cite(c: RetrievedChunk) -> str:
    return f"[{c.path}:{c.start_line}-{c.end_line}]"


def _describe(c: RetrievedChunk) -> str:
    """One line about a chunk: its doc text if present, else its first meaningful code line."""
    body = [ln for ln in c.body.strip().split("\n") if ln.strip()]
    code = [ln.strip() for ln in body if not IMPORT_LINE.match(ln)] or [ln.strip() for ln in body]
    for ln in body[1:6]:
        s = ln.strip().strip("\"'/*# ")
        if len(s) > 12 and not s.startswith(
            ("def ", "class ", "function", "return", "import", "@", "from ")
        ):
            return clean_doc(s)
    first = code[0] if code else ""
    return f"starts with `{first[:70]}`" if first else "(empty)"


def offline_answer(state: ChatState) -> str:
    """Deterministic, extractive answer used when no LLM is configured."""
    chunks = state.get("retrieved", [])
    trace = state.get("trace", [])
    out: list[str] = []
    if trace:
        out.append(f"Here is the execution path starting at `{trace[0]['symbol']}`:")
        out.append("")
        for s in trace[:12]:
            callees = [c.split(".")[-1] for c in s["calls"]][:4]
            tail = f"; it calls {', '.join(callees)}" if callees else ""
            out.append(
                f"{s['step']}. `{s['symbol']}` runs [{s['file']}:{s['start']}-{s['end']}]{tail}."
            )
        unresolved = sorted({u for s in trace for u in s["unresolved"]})[:6]
        if unresolved:
            out += [
                "",
                "Calls that leave the repository or could not be resolved statically: "
                + ", ".join(unresolved)
                + ".",
            ]
    elif chunks:
        out.append("The most relevant code for your question:")
        out.append("")
        for c in chunks[:5]:
            name = c.symbol_name.split(".")[-1] if c.symbol_name else c.path
            label = f"`{name}`" if c.symbol_id and name in c.body else f"**{c.path}**"
            out.append(f"- {label} {_cite(c)} — {_describe(c)}")
    else:
        out.append("I couldn't find code related to that question in this repository.")
    out += [
        "",
        "_Offline mode: answers are extracted from the code index. Add an LLM API key "
        "(Settings → your own key, or `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`) for full explanations._",
    ]
    return "\n".join(out)


async def explainer_node(state: ChatState, deps: AgentDeps) -> ChatState:
    writer = get_stream_writer()
    messages = build_messages(state, deps)
    temperature = 0.2 if state.get("level") == "viva" else 0.4
    parts: list[str] = []
    seen: set[tuple[str, int, int]] = set()
    async for item in deps.llm.stream(
        "explainer",
        messages,
        deps.opts,
        temperature=temperature,
        fallback=lambda: offline_answer(state),
    ):
        if isinstance(item, LLMResult):
            continue
        parts.append(item)
        writer({"event": "token", "data": {"text": item}})
        if "]" in item:
            for c in parse_citations("".join(parts)):
                key = (c.path, c.start, c.end)
                if key not in seen:
                    seen.add(key)
                    writer({"event": "citation", "data": c.to_dict()})
    return {"draft": "".join(parts), "llm_calls": state.get("llm_calls", 0) + 1}

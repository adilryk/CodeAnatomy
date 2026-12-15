"""Tracer: deterministic DFS over call edges from an entry symbol (depth ≤ 6, cycle-safe).

The LLM never decides the path – it only narrates the steps this module produces.
Unresolved calls are listed with their raw text, never invented.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from langgraph.config import get_stream_writer
from sqlalchemy import text

from app.agents.deps import AgentDeps
from app.agents.state import ChatState, TraceStep

MAX_DEPTH = 6
MAX_STEPS = 30
# Builtins and ubiquitous container/string/log methods: real but uninformative in a trace.
_NOISE = frozenset(
    "print len str int float bool dict list set tuple isinstance issubclass range super type "
    "getattr setattr hasattr format repr sorted reversed enumerate zip map filter min max sum any "
    "all iter next open require append extend insert pop remove clear copy get items keys values "
    "update setdefault add discard split rsplit join strip lstrip rstrip lower upper replace "
    "startswith endswith encode decode count index find search match sub subn group fullmatch "
    "log debug info warning error exception toString push forEach then catch Println Printf "
    "Sprintf Errorf size length".split()
)


@dataclass(frozen=True)
class SymRow:
    id: int
    name: str
    qualified_name: str
    kind: str
    path: str
    start: int
    end: int


@dataclass(frozen=True)
class EdgeRow:
    caller: int
    callee: int | None
    name: str
    line: int


EdgeFetcher = Callable[[list[int]], Awaitable[list[EdgeRow]]]
SymFetcher = Callable[[list[int]], Awaitable[dict[int, SymRow]]]


async def trace_from(
    entry: int,
    fetch_edges: EdgeFetcher,
    fetch_symbols: SymFetcher,
    max_depth: int = MAX_DEPTH,
    max_steps: int = MAX_STEPS,
) -> list[TraceStep]:
    """Depth-first, call order (by line), each symbol visited once."""
    syms = await fetch_symbols([entry])
    if entry not in syms:
        return []
    edges_by_caller: dict[int, list[EdgeRow]] = {}

    async def edges_of(sid: int) -> list[EdgeRow]:
        if sid not in edges_by_caller:
            rows = await fetch_edges([sid])
            edges_by_caller[sid] = sorted(rows, key=lambda e: (e.line, e.name))
        return edges_by_caller[sid]

    steps: list[TraceStep] = []
    visited: set[int] = set()

    async def visit(sid: int, depth: int) -> None:
        if sid in visited or len(steps) >= max_steps:
            return
        visited.add(sid)
        edges = await edges_of(sid)
        callee_ids = [e.callee for e in edges if e.callee is not None]
        known = await fetch_symbols([c for c in callee_ids if c not in syms])
        syms.update(known)
        s = syms[sid]
        calls = list(dict.fromkeys(syms[c].qualified_name for c in callee_ids if c in syms))
        unresolved = list(
            dict.fromkeys(
                e.name
                for e in edges
                if e.callee is None
                and e.name.split(".")[-1] not in _NOISE
                and not e.name.startswith("console.")
            )
        )
        steps.append(
            TraceStep(
                step=len(steps) + 1,
                depth=depth,
                symbol_id=s.id,
                symbol=s.name,
                qualified_name=s.qualified_name,
                file=s.path,
                start=s.start,
                end=s.end,
                calls=calls,
                unresolved=unresolved[:10],
            )
        )
        if depth >= max_depth:
            return
        for c in dict.fromkeys(callee_ids):
            if c in syms and syms[c].kind != "class":
                await visit(c, depth + 1)

    await visit(entry, 0)
    return steps


def db_fetchers(deps: AgentDeps, snapshot_id: uuid.UUID) -> tuple[EdgeFetcher, SymFetcher]:
    async def fetch_edges(ids: list[int]) -> list[EdgeRow]:
        async with deps.sessions() as s:
            rows = await s.execute(
                text(
                    "SELECT caller_symbol_id, callee_symbol_id, callee_name, line FROM edges "
                    "WHERE snapshot_id = :sid AND kind = 'call' AND caller_symbol_id = ANY(:ids)"
                ),
                {"sid": snapshot_id, "ids": ids},
            )
            return [EdgeRow(r[0], r[1], r[2], r[3]) for r in rows]

    async def fetch_symbols(ids: list[int]) -> dict[int, SymRow]:
        if not ids:
            return {}
        async with deps.sessions() as s:
            rows = await s.execute(
                text(
                    "SELECT y.id, y.name, y.qualified_name, y.kind, f.path, y.start_line, y.end_line "
                    "FROM symbols y JOIN files f ON f.id = y.file_id WHERE y.id = ANY(:ids)"
                ),
                {"ids": ids},
            )
            return {r[0]: SymRow(*r) for r in rows}

    return fetch_edges, fetch_symbols


async def resolve_entry(
    deps: AgentDeps, name: str | None, retrieved_symbol_ids: list[int]
) -> int | None:
    """Find the symbol the user means: exact qualified suffix > name match, prefer callables
    with outgoing calls and those already retrieved."""
    if name:
        clean = name.strip("`() ").replace("::", ".")
        last = clean.split(".")[-1]
        async with deps.sessions() as s:
            rows = (
                await s.execute(
                    text(
                        """
                SELECT y.id, y.qualified_name, y.kind,
                       (SELECT count(*) FROM edges e WHERE e.caller_symbol_id = y.id AND e.kind = 'call') AS out_deg
                  FROM symbols y
                 WHERE y.snapshot_id = :sid AND y.kind <> 'module' AND y.name = :last
                """
                    ),
                    {"sid": deps.snapshot_id, "last": last},
                )
            ).all()
        if rows:

            def rank(r: tuple[int, str, str, int]) -> tuple[int, int, int, int]:
                return (
                    int(r[1] == clean or r[1].endswith("." + clean)),
                    int(r[0] in retrieved_symbol_ids),
                    int(r[2] in ("function", "method")),
                    r[3],
                )

            best = max(rows, key=rank)
            return int(best[0])
    return retrieved_symbol_ids[0] if retrieved_symbol_ids else None


async def tracer_node(state: ChatState, deps: AgentDeps) -> ChatState:
    retrieved_ids = [c.symbol_id for c in state.get("retrieved", []) if c.symbol_id is not None]
    entry = await resolve_entry(deps, state.get("entry_symbol"), retrieved_ids)
    if entry is None:
        return {"trace": []}
    fetch_edges, fetch_symbols = db_fetchers(deps, deps.snapshot_id)
    steps = await trace_from(entry, fetch_edges, fetch_symbols)
    writer = get_stream_writer()
    for step in steps:
        writer({"event": "trace_step", "data": dict(step)})
    # make sure every traced symbol's code is in the explainer's context
    have = {c.symbol_id for c in state.get("retrieved", [])}
    missing = [s["symbol_id"] for s in steps[:10] if s["symbol_id"] not in have]
    extra = []
    if missing:
        from app.retrieval.hybrid import load_chunks

        async with deps.sessions() as s:
            rows = await s.execute(
                text(
                    "SELECT DISTINCT ON (symbol_id) id FROM chunks WHERE symbol_id = ANY(:ids) "
                    "ORDER BY symbol_id, start_line"
                ),
                {"ids": missing},
            )
            extra = await load_chunks(s, [r[0] for r in rows])
        for c in extra:
            c.source = "trace"
    return {"trace": steps, "retrieved": [*state.get("retrieved", []), *extra]}

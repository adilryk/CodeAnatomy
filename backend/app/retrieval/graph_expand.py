"""Graph expansion: add callers/callees (depth 1) of the top hits to supply execution context."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.retrieval.types import RetrievedChunk

MAX_EXTRA = 8


async def expand(
    s: AsyncSession,
    snapshot_id: uuid.UUID,
    hits: Sequence[RetrievedChunk],
    exclude: set[int],
    max_extra: int = MAX_EXTRA,
) -> list[RetrievedChunk]:
    sym_ids = [h.symbol_id for h in hits if h.symbol_id is not None]
    if not sym_ids:
        return []
    rows = await s.execute(
        text(
            """
            WITH nb AS (
              SELECT e.callee_symbol_id AS sid, min(array_position(CAST(:ids AS bigint[]), e.caller_symbol_id)) AS pos
                FROM edges e
               WHERE e.snapshot_id = :snap AND e.kind = 'call' AND e.caller_symbol_id = ANY(:ids)
                 AND e.callee_symbol_id IS NOT NULL
               GROUP BY 1
              UNION ALL
              SELECT e.caller_symbol_id, min(array_position(CAST(:ids AS bigint[]), e.callee_symbol_id)) + 0.5
                FROM edges e
               WHERE e.snapshot_id = :snap AND e.kind = 'call' AND e.callee_symbol_id = ANY(:ids)
                 AND e.caller_symbol_id IS NOT NULL
               GROUP BY 1
            )
            SELECT DISTINCT ON (c.symbol_id) c.id, c.path, c.start_line, c.end_line, c.symbol_name,
                   c.symbol_id, c.text, c.tokens, nb.pos
              FROM nb JOIN chunks c ON c.symbol_id = nb.sid
             WHERE NOT (c.symbol_id = ANY(:ids))
             ORDER BY c.symbol_id, c.start_line
            """
        ),
        {"ids": sym_ids, "snap": snapshot_id},
    )
    found = sorted(rows, key=lambda r: r.pos)
    out: list[RetrievedChunk] = []
    for r in found:
        if r.id in exclude:
            continue
        out.append(
            RetrievedChunk(
                r.id,
                r.path,
                r.start_line,
                r.end_line,
                r.symbol_name,
                r.symbol_id,
                r.text,
                r.tokens,
                0.0,
                "graph",
            )
        )
        if len(out) >= max_extra:
            break
    return out

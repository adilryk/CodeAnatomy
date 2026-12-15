"""arq task functions."""

from __future__ import annotations

import uuid
from typing import Any

from app.indexing.pipeline import IndexDeps, index_snapshot


async def index_snapshot_task(ctx: dict[str, Any], snapshot_id: str) -> None:
    deps: IndexDeps = ctx["index_deps"]
    await index_snapshot(uuid.UUID(snapshot_id), deps)

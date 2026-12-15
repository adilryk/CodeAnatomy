"""Repos & snapshots: create/index, status, tree, files, symbols, summary, trace."""

from __future__ import annotations

import asyncio
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, status
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.deps import AgentDeps
from app.agents.nodes.tracer import db_fetchers, resolve_entry, trace_from
from app.core.errors import AppError
from app.core.logging import get_logger
from app.deps import ServicesDep, SessionDep, UserDep, enforce
from app.indexing.pipeline import IndexDeps, index_snapshot
from app.ingestion.github import GitHubClient, RepoInfo, parse_repo_url
from app.ingestion.github_app import installation_token
from app.llm.client import CallOptions
from app.models import File, Repo, Snapshot, Symbol
from app.schemas import (
    DemoOut,
    FileOut,
    RepoCreate,
    RepoOut,
    SnapshotCreated,
    SnapshotOut,
    SummaryOut,
    SymbolOut,
    TraceOut,
    TraceRequest,
    TraceStepOut,
    TreeEntry,
)

router = APIRouter(tags=["repos"])
log = get_logger(__name__)
_background: set[asyncio.Task[None]] = set()


def snapshot_out(snap: Snapshot, repo: Repo) -> SnapshotOut:
    stats = dict(snap.stats_json or {})
    return SnapshotOut(
        id=snap.id,
        repo_id=snap.repo_id,
        repo=f"{repo.owner}/{repo.name}",
        ref=snap.ref,
        commit_sha=snap.commit_sha,
        status=snap.status,
        stage=snap.stage,
        progress=snap.progress,
        error=snap.error,
        error_code=stats.pop("error_code", None),
        stats=stats,
        created_at=snap.created_at,
    )


async def get_snapshot(
    session: AsyncSession, snapshot_id: uuid.UUID, require_ready: bool = False
) -> Snapshot:
    snap = await session.get(Snapshot, snapshot_id)
    if snap is None:
        raise AppError("not_found", "That repository snapshot doesn't exist.")
    if require_ready and snap.status != "ready":
        if snap.status == "failed":
            raise AppError("not_found", snap.error or "Indexing failed for this snapshot.")
        raise AppError(
            "index_in_progress",
            "This repository is still being indexed. Try again shortly.",
            progress=snap.progress,
        )
    return snap


async def enqueue_index(svc: ServicesDep, snapshot_id: uuid.UUID) -> None:
    if svc.arq is not None and not svc.settings.index_inline:
        await svc.arq.enqueue_job(
            "index_snapshot_task", str(snapshot_id), _job_id=f"index:{snapshot_id}"
        )
        return
    deps = IndexDeps(svc.settings, svc.sessions, svc.index_embedder(), svc.llm, svc.http)
    task = asyncio.create_task(index_snapshot(snapshot_id, deps))
    _background.add(task)
    task.add_done_callback(_background.discard)


@router.get("/demo", response_model=DemoOut)
async def demo(svc: ServicesDep) -> DemoOut:
    return DemoOut(url=svc.settings.demo_repo_url, ref=svc.settings.demo_repo_ref or None)


@router.post("/repos", response_model=SnapshotCreated, status_code=status.HTTP_202_ACCEPTED)
async def create_repo(
    body: RepoCreate, svc: ServicesDep, session: SessionDep, user: UserDep
) -> SnapshotCreated:
    ref = parse_repo_url(body.url, body.ref)
    token = svc.settings.github_token or None
    gh = GitHubClient(svc.http, token)
    visibility = "public"
    try:
        info: RepoInfo = await gh.resolve(ref)
    except AppError as exc:
        if (
            exc.code != "not_found"
            or not svc.settings.github_app_id
            or not exc.extra.get("private_possible")
        ):
            raise
        inst = await installation_token(
            svc.http, svc.settings.github_app_id, svc.settings.github_app_private_key, ref
        )
        info = await GitHubClient(svc.http, inst).resolve(ref)
    if info.private:
        visibility = "private"
    if (
        info.size_kb > svc.settings.max_repo_mb * 1024 * 10
    ):  # history-inclusive size; generous guard
        raise AppError(
            "repo_too_large",
            f"This repository is larger than the {svc.settings.max_repo_mb} MB limit.",
            max_mb=svc.settings.max_repo_mb,
        )

    repo = (
        await session.execute(select(Repo).where(Repo.owner == info.owner, Repo.name == info.name))
    ).scalar_one_or_none()
    if repo is None:
        repo = Repo(
            owner=info.owner,
            name=info.name,
            visibility=visibility,
            default_branch=info.default_branch,
            created_by=user.id,
        )
        session.add(repo)
        await session.flush()
    else:
        repo.visibility, repo.default_branch = visibility, info.default_branch
    snap = (
        await session.execute(
            select(Snapshot).where(
                Snapshot.repo_id == repo.id, Snapshot.commit_sha == info.commit_sha
            )
        )
    ).scalar_one_or_none()
    if snap is not None and snap.status != "failed":
        await session.commit()
        return SnapshotCreated(snapshot_id=snap.id, repo_id=repo.id, status=snap.status)
    await enforce(svc, user, "index")
    if snap is None:
        snap = Snapshot(
            repo_id=repo.id,
            ref=ref.ref or info.default_branch,
            commit_sha=info.commit_sha,
            status="queued",
            stage="queued",
            progress=0,
            stats_json={},
            created_by=user.id,
        )
        session.add(snap)
    else:
        snap.status, snap.stage, snap.progress, snap.error = "queued", "queued", 0, None
    await session.commit()
    await enqueue_index(svc, snap.id)
    log.info("index_enqueued", snapshot_id=str(snap.id), repo=f"{repo.owner}/{repo.name}")
    return SnapshotCreated(snapshot_id=snap.id, repo_id=repo.id, status=snap.status)


@router.get("/repos/{repo_id}", response_model=RepoOut)
async def get_repo(repo_id: uuid.UUID, session: SessionDep) -> RepoOut:
    repo = (
        await session.execute(
            select(Repo).options(selectinload(Repo.snapshots)).where(Repo.id == repo_id)
        )
    ).scalar_one_or_none()
    if repo is None:
        raise AppError("not_found", "Repository not found.")
    return RepoOut(
        id=repo.id,
        owner=repo.owner,
        name=repo.name,
        visibility=repo.visibility,
        default_branch=repo.default_branch,
        snapshots=[snapshot_out(s, repo) for s in repo.snapshots],
    )


@router.get("/snapshots/{snapshot_id}", response_model=SnapshotOut)
async def get_snapshot_status(snapshot_id: uuid.UUID, session: SessionDep) -> SnapshotOut:
    snap = await get_snapshot(session, snapshot_id)
    repo = await session.get(Repo, snap.repo_id)
    assert repo is not None
    return snapshot_out(snap, repo)


@router.get("/snapshots/{snapshot_id}/tree", response_model=list[TreeEntry])
async def get_tree(snapshot_id: uuid.UUID, session: SessionDep) -> list[TreeEntry]:
    await get_snapshot(session, snapshot_id, require_ready=True)
    rows = await session.execute(
        select(File.path, File.language, File.loc)
        .where(File.snapshot_id == snapshot_id)
        .order_by(File.path)
    )
    return [TreeEntry(path=p, language=lang, loc=loc) for p, lang, loc in rows.all()]


@router.get("/snapshots/{snapshot_id}/files", response_model=FileOut)
async def get_file(
    snapshot_id: uuid.UUID,
    session: SessionDep,
    path: Annotated[str, Query(min_length=1, max_length=1000)],
) -> FileOut:
    await get_snapshot(session, snapshot_id, require_ready=True)
    f = (
        await session.execute(
            select(File).where(File.snapshot_id == snapshot_id, File.path == path)
        )
    ).scalar_one_or_none()
    if f is None:
        raise AppError("not_found", "That file isn't part of this repository snapshot.")
    # content was redacted at ingestion time (line count preserved)
    return FileOut(path=f.path, language=f.language, loc=f.loc, content=f.content)


@router.get("/snapshots/{snapshot_id}/symbols", response_model=list[SymbolOut])
async def search_symbols(
    snapshot_id: uuid.UUID,
    session: SessionDep,
    q: Annotated[str, Query(max_length=200)] = "",
    path: Annotated[str | None, Query(max_length=1000)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 30,
) -> list[SymbolOut]:
    await get_snapshot(session, snapshot_id, require_ready=True)
    rows = await session.execute(
        text(
            """
        SELECT y.id, y.name, y.qualified_name, y.kind, f.path, y.start_line, y.end_line, y.signature,
               y.docstring,
               (SELECT count(*) FROM edges e WHERE e.callee_symbol_id = y.id AND e.kind = 'call') AS callers,
               (SELECT count(*) FROM edges e WHERE e.caller_symbol_id = y.id AND e.kind = 'call') AS callees
          FROM symbols y JOIN files f ON f.id = y.file_id
         WHERE y.snapshot_id = :sid AND y.kind <> 'module'
           AND (:q = '' OR y.name ILIKE :like OR y.qualified_name ILIKE :like)
           AND (CAST(:path AS text) IS NULL OR f.path = :path)
         ORDER BY (lower(y.name) = lower(:q)) DESC, (y.name ILIKE :prefix) DESC,
                  callers DESC, length(y.qualified_name), y.id
         LIMIT :limit
        """
        ),
        {
            "sid": snapshot_id,
            "q": q.strip(),
            "like": f"%{q.strip()}%",
            "prefix": f"{q.strip()}%",
            "limit": limit,
            "path": path,
        },
    )
    return [
        SymbolOut(
            id=r.id,
            name=r.name,
            qualified_name=r.qualified_name,
            kind=r.kind,
            path=r.path,
            start_line=r.start_line,
            end_line=r.end_line,
            signature=r.signature,
            docstring=r.docstring,
            callers=r.callers,
            callees=r.callees,
        )
        for r in rows
    ]


@router.get("/snapshots/{snapshot_id}/summary", response_model=SummaryOut)
async def get_summary(snapshot_id: uuid.UUID, session: SessionDep) -> SummaryOut:
    snap = await get_snapshot(session, snapshot_id, require_ready=True)
    return SummaryOut(
        summary_md=snap.summary_md or "",
        suggested_questions=list((snap.stats_json or {}).get("suggested_questions", [])),
    )


@router.post("/snapshots/{snapshot_id}/trace", response_model=TraceOut)
async def trace(
    snapshot_id: uuid.UUID, body: TraceRequest, svc: ServicesDep, session: SessionDep, user: UserDep
) -> TraceOut:
    """Deterministic call-graph trace – no LLM involved."""
    await get_snapshot(session, snapshot_id, require_ready=True)
    deps = AgentDeps(
        svc.sessions, svc.llm, svc.retriever, None, CallOptions(user_id=user.id), snapshot_id
    )
    entry = await resolve_entry(deps, body.entry_symbol, [])
    if entry is None:
        raise AppError("not_found", f"No function or class named '{body.entry_symbol}' was found.")
    fe, fs = db_fetchers(deps, snapshot_id)
    steps = await trace_from(entry, fe, fs, max_depth=body.depth)
    return TraceOut(entry_symbol=body.entry_symbol, steps=[TraceStepOut(**s) for s in steps])


async def count_symbols(session: Any, snapshot_id: uuid.UUID) -> int:
    return int(
        (
            await session.execute(
                select(func.count()).select_from(Symbol).where(Symbol.snapshot_id == snapshot_id)
            )
        ).scalar_one()
    )

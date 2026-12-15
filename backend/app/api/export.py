"""Exports: study guide (.md), viva report (.md), Anki (.csv)."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter
from fastapi.responses import Response
from sqlalchemy import select, text

from app.agents.deps import AgentDeps
from app.agents.nodes.examiner import offline_questions
from app.agents.nodes.tracer import db_fetchers, trace_from
from app.api.repos import get_snapshot
from app.api.viva import load_session, report_questions, top_symbol_facts
from app.deps import ServicesDep, SessionDep, UserDep
from app.export.anki import Card, render_anki_csv
from app.export.markdown import (
    GuideQA,
    GuideSymbol,
    StudyGuide,
    render_study_guide,
    render_viva_report,
)
from app.llm.client import CallOptions
from app.models import Repo, Snapshot, VivaQuestion

router = APIRouter(tags=["export"])


def _filename(repo: Repo, snap: Snapshot, kind: str, ext: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{repo.name}-{snap.commit_sha[:7]}-{kind}")
    return f"{base}.{ext}"


def _download(body: str, filename: str, media: str) -> Response:
    return Response(
        body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/snapshots/{snapshot_id}/export.md")
async def study_guide(
    snapshot_id: uuid.UUID, svc: ServicesDep, session: SessionDep, user: UserDep
) -> Response:
    snap = await get_snapshot(session, snapshot_id, require_ready=True)
    repo = await session.get(Repo, snap.repo_id)
    assert repo is not None
    rows = (
        await session.execute(
            text(
                """
        SELECT y.name, y.qualified_name, y.kind, f.path, y.start_line, y.end_line, y.docstring,
               (SELECT count(*) FROM edges e WHERE e.kind='call' AND (e.caller_symbol_id=y.id OR e.callee_symbol_id=y.id)) d
          FROM symbols y JOIN files f ON f.id = y.file_id
         WHERE y.snapshot_id = :sid ORDER BY f.path, y.start_line
        """
            ),
            {"sid": snapshot_id},
        )
    ).all()
    modules: dict[str, list[GuideSymbol]] = {}
    for r in rows:
        modules.setdefault(r.path, []).append(
            GuideSymbol(
                r.name, r.qualified_name, r.kind, r.path, r.start_line, r.end_line, r.docstring, r.d
            )
        )
    ranked = sorted(modules, key=lambda p: -sum(s.degree for s in modules[p]))[:15]
    modules = {p: modules[p] for p in sorted(ranked)}
    facts = await top_symbol_facts(session, snapshot_id, limit=12)
    deps = AgentDeps(
        svc.sessions, svc.llm, svc.retriever, None, CallOptions(user_id=user.id), snapshot_id
    )
    fe, fs = db_fetchers(deps, snapshot_id)
    flows = []
    id_rows = (
        await session.execute(
            text(
                "SELECT y.id FROM symbols y WHERE y.snapshot_id = :sid AND y.kind IN ('function','method') "
                "AND NOT EXISTS (SELECT 1 FROM edges e WHERE e.callee_symbol_id = y.id) "
                "ORDER BY (SELECT count(*) FROM edges e WHERE e.caller_symbol_id = y.id AND e.callee_symbol_id IS NOT NULL) DESC "
                "LIMIT 3"
            ),
            {"sid": snapshot_id},
        )
    ).all()
    for (sid,) in id_rows:
        steps = await trace_from(sid, fe, fs, max_depth=4, max_steps=12)
        if len(steps) > 1:
            flows.append(steps)
    qa = [
        GuideQA(q.text, q.model_answer, q.category)
        for q in offline_questions(facts, 7, "standard", None)
    ]
    guide = StudyGuide(
        f"{repo.owner}/{repo.name}", snap.commit_sha, snap.summary_md or "", modules, flows, qa
    )
    return _download(
        render_study_guide(guide),
        _filename(repo, snap, "study-guide", "md"),
        "text/markdown; charset=utf-8",
    )


async def _viva_context(
    session_id: uuid.UUID, session: SessionDep, user: UserDep
) -> tuple[Repo, Snapshot, str, list[VivaQuestion]]:
    vs = await load_session(session, session_id, user.id)
    snap = await session.get(Snapshot, vs.snapshot_id)
    assert snap is not None
    repo = await session.get(Repo, snap.repo_id)
    assert repo is not None
    qs = list(
        (
            await session.execute(
                select(VivaQuestion)
                .where(VivaQuestion.session_id == vs.id)
                .order_by(VivaQuestion.position)
            )
        ).scalars()
    )
    return repo, snap, vs.difficulty, qs


@router.get("/viva/{session_id}/export.md")
async def viva_report(session_id: uuid.UUID, session: SessionDep, user: UserDep) -> Response:
    repo, snap, difficulty, qs = await _viva_context(session_id, session, user)
    body = render_viva_report(
        f"{repo.owner}/{repo.name}", snap.commit_sha, difficulty, report_questions(qs)
    )
    return _download(
        body, _filename(repo, snap, "viva-report", "md"), "text/markdown; charset=utf-8"
    )


@router.get("/viva/{session_id}/export.csv")
async def viva_anki(session_id: uuid.UUID, session: SessionDep, user: UserDep) -> Response:
    repo, snap, _, qs = await _viva_context(session_id, session, user)
    stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    cards = [
        Card(
            q.text,
            q.model_answer
            + ("\n\nCode: " + ", ".join(q.code_refs_json) if q.code_refs_json else ""),
            ["codeanatomy", repo.name, snap.commit_sha[:7], q.category, stamp],
        )
        for q in qs
    ]
    return _download(
        render_anki_csv(cards), _filename(repo, snap, "anki", "csv"), "text/csv; charset=utf-8"
    )

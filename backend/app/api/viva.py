"""Viva (examiner) sessions: create, answer/skip, state + weak spots."""

from __future__ import annotations

import uuid

from fastapi import APIRouter
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.nodes.examiner import SymbolFact, generate_questions
from app.agents.nodes.grader import grade_answer
from app.api.repos import get_snapshot
from app.core.errors import AppError
from app.deps import OptionsDep, ServicesDep, SessionDep, UserDep, enforce
from app.export.markdown import ReportQuestion, overall_score, weak_spots
from app.models import VivaQuestion, VivaSession
from app.retrieval.fts import TEST_PATH_RE
from app.schemas import VivaAnswerIn, VivaCreate, VivaQuestionOut, VivaSessionOut, WeakSpot

router = APIRouter(tags=["viva"])


async def top_symbol_facts(
    session: AsyncSession, snapshot_id: uuid.UUID, limit: int = 24
) -> list[SymbolFact]:
    """Symbols worth examining: central in the call graph *and* substantial.

    Score = 2 x resolved callees + callers + size bonus + docstring bonus, so orchestrating
    functions outrank tiny utilities that are merely called often.
    """
    rows = (
        await session.execute(
            text(
                """
        WITH deg AS (
          SELECT y.id,
                 2 * (SELECT count(*) FROM edges e WHERE e.kind = 'call' AND e.caller_symbol_id = y.id
                        AND e.callee_symbol_id IS NOT NULL)
                 + (SELECT count(*) FROM edges e WHERE e.kind = 'call' AND e.callee_symbol_id = y.id)
                 + CASE WHEN y.end_line - y.start_line >= 8 THEN 3 ELSE 0 END
                 + CASE WHEN y.docstring IS NOT NULL THEN 2 ELSE 0 END AS d
            FROM symbols y WHERE y.snapshot_id = :sid AND y.kind IN ('function', 'method', 'class')
              AND y.name NOT LIKE '\\_\\_%'
        )
        SELECT y.id, y.name, y.qualified_name, y.kind, f.path, y.start_line, y.end_line, y.signature,
               y.docstring, deg.d,
               (SELECT array_agg(DISTINCT c.qualified_name) FROM edges e JOIN symbols c ON c.id = e.callee_symbol_id
                 WHERE e.caller_symbol_id = y.id AND e.kind = 'call') AS callees,
               (SELECT ch.text FROM chunks ch WHERE ch.symbol_id = y.id ORDER BY ch.start_line LIMIT 1) AS code
          FROM deg JOIN symbols y ON y.id = deg.id JOIN files f ON f.id = y.file_id
         WHERE f.path !~* :test_re
         ORDER BY deg.d DESC, (y.docstring IS NOT NULL) DESC, y.id
         LIMIT :limit
        """
            ),
            {"sid": snapshot_id, "limit": limit, "test_re": TEST_PATH_RE},
        )
    ).all()
    return [
        SymbolFact(
            r.name,
            r.qualified_name,
            r.kind,
            r.path,
            r.start_line,
            r.end_line,
            r.signature,
            r.docstring,
            list(r.callees or []),
            (r.code or "").split("\n", 1)[-1],
        )
        for r in rows
    ]


def question_out(q: VivaQuestion) -> VivaQuestionOut:
    revealed = q.status in ("answered", "skipped")
    return VivaQuestionOut(
        id=q.id,
        position=q.position,
        text=q.text,
        category=q.category,
        topic=q.topic,
        difficulty=q.difficulty,
        status=q.status,
        user_answer=q.user_answer,
        score=q.score,
        covered=q.covered_json if revealed else None,
        missed=q.missed_json if revealed else None,
        incorrect=q.incorrect_json if revealed else None,
        feedback_md=q.feedback_md,
        model_answer=q.model_answer if revealed else None,
        code_refs=q.code_refs_json if revealed else None,
    )


def report_questions(qs: list[VivaQuestion]) -> list[ReportQuestion]:
    return [
        ReportQuestion(
            q.text,
            q.category,
            q.topic,
            q.status,
            q.user_answer,
            q.score,
            list(q.covered_json or []),
            list(q.missed_json or []),
            list(q.incorrect_json or []),
            q.feedback_md,
            q.model_answer,
            list(q.code_refs_json or []),
        )
        for q in qs
    ]


async def load_session(
    session: AsyncSession, session_id: uuid.UUID, user_id: uuid.UUID
) -> VivaSession:
    vs = await session.get(VivaSession, session_id)
    if vs is None or vs.user_id != user_id:
        raise AppError("not_found", "Viva session not found.")
    return vs


async def session_out(session: AsyncSession, vs: VivaSession) -> VivaSessionOut:
    qs = list(
        (
            await session.execute(
                select(VivaQuestion)
                .where(VivaQuestion.session_id == vs.id)
                .order_by(VivaQuestion.position)
            )
        ).scalars()
    )
    rq = report_questions(qs)
    ws = weak_spots(rq)
    return VivaSessionOut(
        id=vs.id,
        snapshot_id=vs.snapshot_id,
        difficulty=vs.difficulty,
        status=vs.status,
        focus=vs.focus,
        overall_score=overall_score(rq),
        questions=[question_out(q) for q in qs],
        weak_categories=[WeakSpot(name=n, score=s, count=c) for n, s, c in ws["categories"]],
        weak_topics=[WeakSpot(name=n, score=s, count=c) for n, s, c in ws["topics"]],
    )


@router.post("/snapshots/{snapshot_id}/viva", response_model=VivaSessionOut, status_code=201)
async def create_session(
    snapshot_id: uuid.UUID,
    body: VivaCreate,
    svc: ServicesDep,
    session: SessionDep,
    user: UserDep,
    opts: OptionsDep,
) -> VivaSessionOut:
    snap = await get_snapshot(session, snapshot_id, require_ready=True)
    await enforce(svc, user, "chat")
    facts = await top_symbol_facts(session, snapshot_id)
    if not facts:
        raise AppError(
            "unsupported_language", "There isn't enough parsed code here to build viva questions."
        )
    questions = await generate_questions(
        svc.llm, opts, snap.summary_md or "", facts, body.num_questions, body.difficulty, body.focus
    )
    vs = VivaSession(
        user_id=user.id, snapshot_id=snapshot_id, difficulty=body.difficulty, focus=body.focus
    )
    session.add(vs)
    await session.flush()
    for i, q in enumerate(questions):
        session.add(
            VivaQuestion(
                session_id=vs.id,
                position=i,
                text=q.text,
                topic=q.topic or "",
                category=q.category,
                difficulty=body.difficulty,
                expected_points_json=q.expected_points,
                code_refs_json=q.code_refs,
                model_answer=q.model_answer,
            )
        )
    await session.commit()
    return await session_out(session, vs)


@router.post("/viva/{session_id}/answer", response_model=VivaQuestionOut)
async def answer(
    session_id: uuid.UUID,
    body: VivaAnswerIn,
    svc: ServicesDep,
    session: SessionDep,
    user: UserDep,
    opts: OptionsDep,
) -> VivaQuestionOut:
    vs = await load_session(session, session_id, user.id)
    q = await session.get(VivaQuestion, body.question_id)
    if q is None or q.session_id != vs.id:
        raise AppError("not_found", "Question not found in this session.")
    if q.status != "pending":
        return question_out(q)
    if body.skip:
        q.status, q.score = "skipped", 0.0
        q.missed_json = list(q.expected_points_json or [])
        q.feedback_md = "Skipped — review the model answer below."
    else:
        g = await grade_answer(
            svc.llm, opts, q.text, list(q.expected_points_json or []), q.model_answer, body.answer
        )
        q.status, q.user_answer, q.score = "answered", body.answer, g.score
        q.covered_json, q.missed_json, q.incorrect_json, q.feedback_md = (
            g.covered,
            g.missed,
            g.incorrect,
            g.feedback_md,
        )
    remaining = (
        await session.execute(
            select(VivaQuestion.id).where(
                VivaQuestion.session_id == vs.id,
                VivaQuestion.status == "pending",
                VivaQuestion.id != q.id,
            )
        )
    ).first()
    if remaining is None:
        vs.status = "completed"
    await session.commit()
    return question_out(q)


@router.get("/viva/{session_id}", response_model=VivaSessionOut)
async def get_session(session_id: uuid.UUID, session: SessionDep, user: UserDep) -> VivaSessionOut:
    vs = await load_session(session, session_id, user.id)
    return await session_out(session, vs)

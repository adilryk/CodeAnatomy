"""Usage meter and 'delete my data'."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import delete, select

from app.deps import ServicesDep, SessionDep, UserDep
from app.models import Conversation, Repo, Snapshot, UsageLedger, VivaSession
from app.schemas import UsageOut

router = APIRouter(tags=["usage"])


@router.get("/usage", response_model=UsageOut)
async def usage(svc: ServicesDep, user: UserDep) -> UsageOut:
    u = await svc.llm.budget.usage(user.id)
    return UsageOut(
        used=u.used,
        budget=u.budget,
        remaining=u.remaining,
        resets_at=u.resets_at,
        offline_mode=svc.llm.is_offline,
        kill_switch=svc.settings.global_kill_switch,
    )


@router.delete("/me/data", status_code=204)
async def delete_my_data(svc: ServicesDep, session: SessionDep, user: UserDep) -> None:
    """Removes the caller's chats, viva sessions, usage history and the snapshots they created
    (except the public demo snapshot)."""
    await session.execute(delete(Conversation).where(Conversation.user_id == user.id))
    await session.execute(delete(VivaSession).where(VivaSession.user_id == user.id))
    await session.execute(delete(UsageLedger).where(UsageLedger.user_id == user.id))
    demo = svc.settings.demo_repo_url.rstrip("/").split("/")[-2:]
    query = (
        select(Snapshot.id)
        .join(Repo, Repo.id == Snapshot.repo_id)
        .where(Snapshot.created_by == user.id)
    )
    if len(demo) == 2:
        query = query.where(~((Repo.owner == demo[0]) & (Repo.name == demo[1])))
    snaps = (await session.execute(query)).scalars().all()
    if snaps:
        await session.execute(delete(Snapshot).where(Snapshot.id.in_(snaps)))
    await session.commit()

"""Per-user daily token budget + usage ledger + global kill switch."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import AppError
from app.models import UsageLedger


@dataclass(frozen=True)
class UsageToday:
    used: int
    budget: int
    resets_at: datetime

    @property
    def remaining(self) -> int:
        return max(0, self.budget - self.used)


def today() -> date:
    return datetime.now(UTC).date()


def reset_time() -> datetime:
    return datetime.combine(today() + timedelta(days=1), datetime.min.time(), tzinfo=UTC)


class Budget:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        daily_tokens: int,
        kill_switch: bool = False,
    ) -> None:
        self._sessions = sessions
        self.daily_tokens = daily_tokens
        self.kill_switch = kill_switch

    async def usage(self, user_id: uuid.UUID) -> UsageToday:
        async with self._sessions() as s:
            row = (
                await s.execute(
                    select(UsageLedger).where(
                        UsageLedger.user_id == user_id, UsageLedger.day == today()
                    )
                )
            ).scalar_one_or_none()
        used = (row.input_tokens + row.output_tokens) if row else 0
        return UsageToday(used, self.daily_tokens, reset_time())

    async def check(
        self, user_id: uuid.UUID | None, byok: bool = False, estimated_tokens: int = 0
    ) -> None:
        """Raise before a call that the user cannot afford. BYOK calls skip the budget."""
        if byok:
            return
        if self.kill_switch:
            raise AppError(
                "service_disabled",
                "The shared demo budget is switched off. Add your own API key in Settings.",
            )
        if user_id is None:
            return
        usage = await self.usage(user_id)
        if usage.used >= usage.budget or usage.used + estimated_tokens > usage.budget:
            raise AppError(
                "budget_exceeded",
                f"Today's token budget is used up. It resets at {usage.resets_at:%H:%M} UTC, "
                "or add your own API key in Settings.",
                resets_at=usage.resets_at.isoformat(),
            )

    async def record(
        self, user_id: uuid.UUID | None, input_tokens: int, output_tokens: int, cost_usd: float
    ) -> None:
        if user_id is None:
            return
        stmt = insert(UsageLedger).values(
            user_id=user_id,
            day=today(),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd,
        )
        stmt = stmt.on_conflict_do_update(
            constraint="uq_usage_user_day",
            set_={
                "input_tokens": UsageLedger.input_tokens + stmt.excluded.input_tokens,
                "output_tokens": UsageLedger.output_tokens + stmt.excluded.output_tokens,
                "cost_usd": UsageLedger.cost_usd + stmt.excluded.cost_usd,
            },
        )
        async with self._sessions() as s:
            await s.execute(stmt)
            await s.commit()

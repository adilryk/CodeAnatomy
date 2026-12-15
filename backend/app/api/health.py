"""Liveness and readiness."""

from __future__ import annotations

import contextlib

from fastapi import APIRouter
from sqlalchemy import text

from app.deps import ServicesDep
from app.schemas import HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
async def health() -> HealthOut:
    return HealthOut(status="ok")


@router.get("/health/ready", response_model=HealthOut)
async def ready(svc: ServicesDep) -> HealthOut:
    checks = {"db": False, "redis": False}
    with contextlib.suppress(Exception):  # failures are reported in the body
        async with svc.sessions() as s:
            await s.execute(text("SELECT 1"))
        checks["db"] = True
    with contextlib.suppress(Exception):
        checks["redis"] = bool(await svc.redis.ping())
    return HealthOut(status="ok" if all(checks.values()) else "degraded", checks=checks)

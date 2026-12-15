"""FastAPI dependencies: app services container, current user, rate limits, BYOK options."""

from __future__ import annotations

import hashlib
import re
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, Any

import httpx
import jwt
from fastapi import Depends, Header, Request
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.config import Settings
from app.core.errors import AppError
from app.indexing.embedder import Embedder, HashEmbedder, make_embedder
from app.llm.budget import Budget
from app.llm.client import CallOptions, LLMClient, provider_has_key
from app.models import User
from app.retrieval.hybrid import HybridRetriever
from app.security.ratelimit import Bucket, RateLimiter

_CLIENT_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")


@dataclass
class Services:
    settings: Settings
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]
    redis: Redis
    http: httpx.AsyncClient
    llm: LLMClient
    retriever: HybridRetriever
    limiter: RateLimiter
    arq: Any | None = None  # arq ArqRedis pool (None when INDEX_INLINE)

    def embedder_for(self, model: str | None) -> Embedder:
        """Embed queries with the same model the snapshot was indexed with."""
        s = self.settings
        if model and model.startswith("hash-"):
            return HashEmbedder(s.embedding_dim)
        return make_embedder(model or s.embedding_model, s.embedding_dim)

    def index_embedder(self) -> Embedder:
        return index_embedder(self.settings)


def index_embedder(s: Settings) -> Embedder:
    """Real embeddings when a provider key is configured, else the offline hash embedder."""
    if s.embedding_model in ("hash", "fake", "") or not provider_has_key(s.embedding_model):
        return HashEmbedder(s.embedding_dim)
    return make_embedder(s.embedding_model, s.embedding_dim)


def build_llm(settings: Settings, sessions: async_sessionmaker[AsyncSession]) -> LLMClient:
    budget = Budget(sessions, settings.daily_token_budget, settings.global_kill_switch)
    return LLMClient(
        budget=budget,
        default_model=settings.llm_model,
        cheap_model=settings.effective_router_model,
        max_output_tokens=settings.llm_max_output_tokens,
    )


def get_services(request: Request) -> Services:
    return request.app.state.services  # type: ignore[no-any-return]


ServicesDep = Annotated[Services, Depends(get_services)]


async def get_session(svc: ServicesDep) -> AsyncIterator[AsyncSession]:
    async with svc.sessions() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    login: str | None
    anonymous: bool
    ip: str


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return (
        fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")
    )


async def _get_or_create(session: AsyncSession, **match: Any) -> User:
    key, value = next(iter(match.items()))
    user = (
        await session.execute(select(User).where(getattr(User, key) == value))
    ).scalar_one_or_none()
    if user is not None:
        return user
    user = User(**match)
    session.add(user)
    try:
        await session.commit()
    except IntegrityError:  # concurrent first request
        await session.rollback()
        user = (await session.execute(select(User).where(getattr(User, key) == value))).scalar_one()
    return user


async def current_user(
    request: Request,
    svc: ServicesDep,
    session: SessionDep,
    authorization: Annotated[str | None, Header()] = None,
    x_client_id: Annotated[str | None, Header()] = None,
) -> CurrentUser:
    ip = client_ip(request)
    if authorization and authorization.lower().startswith("bearer ") and svc.settings.auth_secret:
        try:
            claims = jwt.decode(
                authorization[7:],
                svc.settings.auth_secret,
                algorithms=["HS256"],
                options={"require": ["sub", "exp"]},
            )
            gh_id = int(claims["sub"])
            user = await _get_or_create(session, github_id=gh_id)
            if claims.get("login") and user.login != claims["login"]:
                user.login = str(claims["login"])[:100]
                await session.commit()
            return CurrentUser(user.id, user.login, False, ip)
        except (jwt.PyJWTError, ValueError, KeyError) as exc:
            raise AppError(
                "invalid_request", "Your session is invalid or expired. Please sign in again."
            ) from exc
    if x_client_id and _CLIENT_ID.match(x_client_id):
        anon_key = f"c:{x_client_id}"
    else:
        anon_key = "ip:" + hashlib.sha256(ip.encode()).hexdigest()[:40]
    user = await _get_or_create(session, anon_key=anon_key)
    return CurrentUser(user.id, None, True, ip)


UserDep = Annotated[CurrentUser, Depends(current_user)]


def call_options(
    user: UserDep,
    x_llm_api_key: Annotated[str | None, Header()] = None,
    x_llm_model: Annotated[str | None, Header()] = None,
) -> CallOptions:
    """BYOK: the key lives only in this request's memory – never stored or logged."""
    key = x_llm_api_key.strip() if x_llm_api_key and x_llm_api_key.strip() else None
    model = x_llm_model.strip()[:100] if key and x_llm_model and x_llm_model.strip() else None
    return CallOptions(user_id=user.id, api_key=key, model=model)


OptionsDep = Annotated[CallOptions, Depends(call_options)]


async def enforce(svc: Services, user: CurrentUser, kind: str) -> None:
    s = svc.settings
    if kind == "chat":
        buckets = [
            (Bucket("chat_user", s.chat_rate_per_hour, 3600), str(user.id)),
            (Bucket("chat_ip", s.chat_rate_per_hour * 3, 3600), user.ip),
        ]
    else:
        buckets = [
            (Bucket("index_user", s.index_rate_per_day, 86400), str(user.id)),
            (Bucket("index_ip", s.index_rate_per_day * 2, 86400), user.ip),
        ]
    for bucket, subject in buckets:
        decision = await svc.limiter.hit(bucket, subject)
        if not decision.allowed:
            what = "questions" if kind == "chat" else "new repositories"
            raise AppError(
                "rate_limited",
                f"You've hit the limit for {what}. Try again in about "
                f"{max(1, decision.retry_after // 60)} minute(s).",
                retry_after=decision.retry_after,
            )

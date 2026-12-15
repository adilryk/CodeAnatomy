"""Redis client factory."""

from __future__ import annotations

from redis.asyncio import Redis


def make_redis(url: str) -> Redis:
    client: Redis = Redis.from_url(url, decode_responses=True)
    return client

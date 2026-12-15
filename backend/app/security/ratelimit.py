"""Redis token-bucket rate limiter (atomic Lua script)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from redis.asyncio import Redis

# KEYS[1]=bucket key; ARGV: capacity, refill_per_sec, now, cost
_LUA = """
local cap = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local cost = tonumber(ARGV[4])
local data = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(data[1])
local ts = tonumber(data[2])
if tokens == nil then tokens = cap; ts = now end
tokens = math.min(cap, tokens + (now - ts) * rate)
local allowed = 0
if tokens >= cost then tokens = tokens - cost; allowed = 1 end
redis.call('HSET', KEYS[1], 'tokens', tokens, 'ts', now)
redis.call('EXPIRE', KEYS[1], math.ceil(cap / rate) + 60)
local retry = 0
if allowed == 0 then retry = math.ceil((cost - tokens) / rate) end
return {allowed, tostring(tokens), retry}
"""


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    remaining: float
    retry_after: int


@dataclass(frozen=True)
class Bucket:
    name: str
    capacity: int
    period_s: int

    @property
    def rate(self) -> float:
        return self.capacity / self.period_s


class RateLimiter:
    def __init__(self, redis: Redis, clock: Callable[[], float] | None = None) -> None:
        self._redis = redis
        self._script = redis.register_script(_LUA)
        self._clock = clock or time.time

    async def hit(
        self, bucket: Bucket, subject: str, cost: int = 1, now: float | None = None
    ) -> RateDecision:
        key = f"rl:{bucket.name}:{subject}"
        ts = now if now is not None else self._clock()
        allowed, remaining, retry = await self._script(
            keys=[key], args=[bucket.capacity, bucket.rate, ts, cost]
        )
        return RateDecision(bool(int(allowed)), float(remaining), int(retry))

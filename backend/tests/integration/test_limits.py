import uuid

import pytest

from app.core.errors import AppError
from app.llm.budget import Budget
from app.models import User
from app.security.ratelimit import Bucket, RateLimiter

pytestmark = pytest.mark.integration


async def test_token_bucket(services):
    rl = RateLimiter(services.redis)
    b = Bucket(f"t{uuid.uuid4().hex[:6]}", capacity=3, period_s=60)
    results = [await rl.hit(b, "u", now=1000.0) for _ in range(4)]
    assert [r.allowed for r in results] == [True, True, True, False]
    assert results[-1].retry_after == 20
    assert (await rl.hit(b, "u", now=1021.0)).allowed  # refilled one token
    assert (await rl.hit(b, "other", now=1000.0)).allowed  # per-subject buckets


async def test_budget_enforced_before_call(services):
    async with services.sessions() as s:
        u = User(anon_key=f"t:{uuid.uuid4().hex}")
        s.add(u)
        await s.commit()
    budget = Budget(services.sessions, daily_tokens=100)
    await budget.check(u.id)
    await budget.record(u.id, 60, 30, 0.001)
    await budget.record(u.id, 5, 5, 0.0)
    assert (await budget.usage(u.id)).used == 100
    with pytest.raises(AppError) as exc:
        await budget.check(u.id)
    assert exc.value.code == "budget_exceeded"
    await budget.check(u.id, byok=True)  # own key bypasses the shared budget
    with pytest.raises(AppError) as exc2:
        await Budget(services.sessions, 100, kill_switch=True).check(u.id)
    assert exc2.value.code == "service_disabled"


async def test_chat_rate_limited_and_budget_api(client, flask_snapshot, services):
    services.settings.chat_rate_per_hour = 2
    try:
        codes = []
        for _ in range(3):
            r = await client.post(
                f"/snapshots/{flask_snapshot}/chat", json={"message": "what is login?"}
            )
            codes.append(r.status_code)
        assert codes == [200, 200, 429]
        assert r.json()["code"] == "rate_limited" and int(r.headers["retry-after"]) > 0
    finally:
        services.settings.chat_rate_per_hour = 30


async def test_snapshot_not_ready(client, services):
    from app.models import Repo, Snapshot

    async with services.sessions() as s:
        repo = Repo(owner="x", name=f"y{uuid.uuid4().hex[:6]}")
        s.add(repo)
        await s.flush()
        snap = Snapshot(
            repo_id=repo.id, commit_sha="a" * 40, status="indexing", progress=40, stats_json={}
        )
        s.add(snap)
        await s.commit()
    r = await client.post(f"/snapshots/{snap.id}/chat", json={"message": "hi"})
    assert r.status_code == 409 and r.json()["code"] == "index_in_progress"

"""Seed the demo snapshot so visitors can try CodeAnatomy without waiting.

  uv run python ../scripts/seed_demo.py                       # index DEMO_REPO_URL @ DEMO_REPO_REF from GitHub
  uv run python ../scripts/seed_demo.py --path ./some/dir --name me/project   # index a local folder

Run from backend/ (or `make seed-demo`). Idempotent: a ready snapshot for the same commit is reused.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import httpx  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.core.db import make_engine, make_sessionmaker  # noqa: E402
from app.deps import build_llm, index_embedder  # noqa: E402
from app.indexing.pipeline import IndexDeps, index_snapshot  # noqa: E402
from app.ingestion.extract import load_directory  # noqa: E402
from app.ingestion.github import GitHubClient, parse_repo_url  # noqa: E402
from app.models import Repo, Snapshot  # noqa: E402
from app.security.limits import IngestLimits  # noqa: E402


def dir_fingerprint(root: Path) -> str:
    h = hashlib.sha1()  # noqa: S324 – content fingerprint, not security
    for p in sorted(root.rglob("*")):
        if p.is_file() and ".git" not in p.parts:
            h.update(p.relative_to(root).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--path", help="index a local directory instead of GitHub")
    ap.add_argument("--name", default="local/project", help="owner/name label for --path")
    args = ap.parse_args()
    s = get_settings()
    engine = make_engine(s.database_url)
    sessions = make_sessionmaker(engine)
    http = httpx.AsyncClient(timeout=60)
    deps = IndexDeps(s, sessions, index_embedder(s), build_llm(s, sessions), http)
    source = None
    if args.path:
        root = Path(args.path).resolve()
        owner, _, name = args.name.partition("/")
        sha, ref, branch = dir_fingerprint(root), "local", "local"

        async def source(*_: object):  # type: ignore[no-untyped-def]
            return load_directory(str(root), IngestLimits.from_settings(s))
    else:
        info = await GitHubClient(http, s.github_token or None).resolve(parse_repo_url(s.demo_repo_url, s.demo_repo_ref or None))
        owner, name, sha, ref, branch = info.owner, info.name, info.commit_sha, s.demo_repo_ref or info.default_branch, info.default_branch
    async with sessions() as db:
        repo = (await db.execute(select(Repo).where(Repo.owner == owner, Repo.name == name))).scalar_one_or_none()
        if repo is None:
            repo = Repo(owner=owner, name=name, visibility="public", default_branch=branch)
            db.add(repo)
            await db.flush()
        snap = (await db.execute(select(Snapshot).where(Snapshot.repo_id == repo.id, Snapshot.commit_sha == sha))).scalar_one_or_none()
        if snap is not None and snap.status == "ready":
            print(f"demo snapshot already ready: {snap.id}")
            await db.commit()
            return
        if snap is None:
            snap = Snapshot(repo_id=repo.id, ref=ref, commit_sha=sha, status="queued", stats_json={})
            db.add(snap)
        await db.commit()
        sid = snap.id
    await index_snapshot(sid, deps, source=source)
    async with sessions() as db:
        done = await db.get(Snapshot, sid)
        print(f"{owner}/{name}: {done.status if done else '?'} -> snapshot {sid}")
        if done and done.error:
            print(f"error: {done.error}")
    await http.aclose()
    await engine.dispose()


if __name__ == "__main__":
    from app.core.winloop import use_selector_loop_on_windows

    use_selector_loop_on_windows()
    asyncio.run(main())

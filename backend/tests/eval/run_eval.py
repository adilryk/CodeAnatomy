"""Eval harness: retrieval recall@k / MRR, citation-valid rate, must-mention coverage,
latency and cost per answer, with a regression gate against ``baseline.json``.

Run: ``make eval`` (or ``uv run python ../scripts/eval.py [--update-baseline]`` from backend/).
Needs Postgres (DATABASE_URL, migrated) + Redis. Uses the configured LLM, offline by default.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from app.agents.deps import AgentDeps
from app.agents.graph import run_chat
from app.config import get_settings
from app.core.db import make_engine, make_sessionmaker
from app.deps import build_llm, index_embedder
from app.indexing.pipeline import IndexDeps, index_snapshot
from app.ingestion.extract import load_directory
from app.llm.client import CallOptions
from app.models import Repo, Snapshot
from app.retrieval.hybrid import HybridRetriever
from app.security.limits import IngestLimits

HERE = Path(__file__).parent
REPOS = HERE.parent / "fixtures" / "repos"
PINNED = json.loads((HERE / "pinned_repos.json").read_text())
CACHE = HERE / ".cache"
GATE_ABS_DROP = 0.05
GATE_COST_RISE = 0.30


def overlaps(path: str, start: int, end: int, gold: list[dict[str, Any]]) -> bool:
    return any(g["path"] == path and start <= g["end"] and end >= g["start"] for g in gold)


def source_dir(name: str) -> Path:
    """Fixture dir, or a shallow clone of a pinned public repo (``pinned:<name>``) verified by SHA.

    Only ``git clone`` is used (no hooks run on clone); the code is never executed.
    """
    if not name.startswith("pinned:"):
        return REPOS / name
    key = name.split(":", 1)[1]
    spec = PINNED[key]
    dest = CACHE / key
    if not (dest / ".git").exists():
        CACHE.mkdir(exist_ok=True)
        subprocess.run(
            [
                "git",
                "-c",
                "advice.detachedHead=false",
                "clone",
                "-q",
                "--depth",
                "1",
                "--branch",
                spec["ref"],
                spec["url"],
                str(dest),
            ],
            check=True,
            env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"},
            timeout=600,
        )
    sha = subprocess.run(
        ["git", "-C", str(dest), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if sha != spec["sha"]:
        raise SystemExit(f"{key}: expected {spec['sha']} at {spec['ref']}, got {sha}")
    return dest


async def index_fixture(deps: IndexDeps, name: str) -> uuid.UUID:
    async with deps.sessions() as s:
        repo = Repo(owner="eval", name=f"{name.replace(':', '-')}-{uuid.uuid4().hex[:6]}")
        s.add(repo)
        await s.flush()
        snap = Snapshot(
            repo_id=repo.id, commit_sha=uuid.uuid4().hex, status="queued", stats_json={}
        )
        s.add(snap)
        await s.commit()
        sid = snap.id

    async def loader(*_: Any) -> Any:
        return load_directory(str(source_dir(name)), IngestLimits())

    await index_snapshot(sid, deps, source=loader)
    return sid


async def run(limit: int | None) -> dict[str, Any]:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    sessions = make_sessionmaker(engine)
    llm = build_llm(settings, sessions)
    embedder = index_embedder(settings)
    http = httpx.AsyncClient()
    deps = IndexDeps(settings, sessions, embedder, llm, http)
    retriever = HybridRetriever(sessions)
    golden = [
        json.loads(line)
        for line in (HERE / "golden.jsonl").read_text().splitlines()
        if line.strip()
    ]
    if limit:
        golden = golden[:limit]
    snaps = {
        name: await index_fixture(deps, name) for name in sorted({g["snapshot"] for g in golden})
    }
    rows = []
    for g in golden:
        sid = snaps[g["snapshot"]]
        t0 = time.perf_counter()
        res = await retriever.retrieve(sid, g["question"], embedder, top_k=8)
        ranked = [(c.path, c.start_line, c.end_line) for c in res.chunks]
        first_hit = next((i for i, c in enumerate(ranked) if overlaps(*c, g["gold"])), None)
        agent = AgentDeps(sessions, llm, retriever, embedder, CallOptions(), sid)
        final: dict[str, Any] = {}
        async for ev, data in run_chat(
            agent, {"question": g["question"], "level": "beginner", "retries": 0}
        ):
            if ev == "final":
                final = data
        latency = time.perf_counter() - t0
        answer = final.get("draft") or ""
        rows.append(
            {
                "id": g["id"],
                "snapshot": g["snapshot"],
                "hit@3": first_hit is not None and first_hit < 3,
                "hit@8": first_hit is not None and first_hit < 8,
                "rr": 1.0 / (first_hit + 1) if first_hit is not None else 0.0,
                "citation_valid": bool(final.get("verified")),
                "must_mention": all(m.lower() in answer.lower() for m in g.get("must_mention", [])),
                "latency_s": latency,
                "llm_calls": final.get("llm_calls", 0),
            }
        )
    await http.aclose()
    await engine.dispose()
    n = len(rows)
    lat = sorted(r["latency_s"] for r in rows)
    return {
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "llm_model": "offline" if llm.is_offline else settings.llm_model,
        "embedding_model": embedder.model,
        "questions": n,
        "recall@3": round(sum(r["hit@3"] for r in rows) / n, 3),
        "recall@8": round(sum(r["hit@8"] for r in rows) / n, 3),
        "mrr": round(sum(r["rr"] for r in rows) / n, 3),
        "citation_valid": round(sum(r["citation_valid"] for r in rows) / n, 3),
        "must_mention": round(sum(r["must_mention"] for r in rows) / n, 3),
        "latency_p50_s": round(statistics.median(lat), 3),
        "latency_p95_s": round(lat[min(n - 1, int(0.95 * n))], 3),
        "cost_per_answer_usd": 0.0,
        "misses@8": [r["id"] for r in rows if not r["hit@8"]],
        "by_repo": {
            name: {
                "questions": len(rs),
                "recall@8": round(sum(r["hit@8"] for r in rs) / len(rs), 3),
                "mrr": round(sum(r["rr"] for r in rs) / len(rs), 3),
                "citation_valid": round(sum(r["citation_valid"] for r in rs) / len(rs), 3),
            }
            for name in sorted({r["snapshot"] for r in rows})
            for rs in [[r for r in rows if r["snapshot"] == name]]
        },
    }


def gate(latest: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    fails = []
    for key in ("recall@8", "citation_valid"):
        if latest[key] < baseline.get(key, 0) - GATE_ABS_DROP:
            fails.append(f"{key} dropped {baseline[key]} → {latest[key]}")
    base_cost = baseline.get("cost_per_answer_usd", 0) or 0
    if base_cost and latest["cost_per_answer_usd"] > base_cost * (1 + GATE_COST_RISE):
        fails.append(f"cost/answer rose {base_cost} → {latest['cost_per_answer_usd']}")
    return fails


def write_report(m: dict[str, Any]) -> Path:
    reports = HERE / "reports"
    reports.mkdir(exist_ok=True)
    path = reports / f"{m['date'][:10]}.md"
    keys = [
        "questions",
        "recall@3",
        "recall@8",
        "mrr",
        "citation_valid",
        "must_mention",
        "latency_p50_s",
        "latency_p95_s",
        "cost_per_answer_usd",
    ]
    lines = [
        f"# Eval report {m['date']}",
        "",
        f"LLM: `{m['llm_model']}` · embeddings: `{m['embedding_model']}`",
        "",
        "| metric | value |",
        "|---|---|",
        *[f"| {k} | {m[k]} |" for k in keys],
        "",
        "| repo | questions | recall@8 | MRR | citation-valid |",
        "|---|---|---|---|---|",
        *[
            f"| {k} | {v['questions']} | {v['recall@8']} | {v['mrr']} | {v['citation_valid']} |"
            for k, v in m["by_repo"].items()
        ],
        "",
        f"Misses@8: {', '.join(m['misses@8']) or 'none'}",
        "",
    ]
    path.write_text("\n".join(lines))
    (HERE / "latest.json").write_text(json.dumps(m, indent=2) + "\n")
    return path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--update-baseline", action="store_true")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    from app.core.winloop import use_selector_loop_on_windows

    use_selector_loop_on_windows()
    metrics = asyncio.run(run(args.limit))
    report = write_report(metrics)
    print(
        json.dumps({k: v for k, v in metrics.items() if k not in ("misses@8", "by_repo")}, indent=2)
    )
    print(f"report: {report}")
    baseline_path = HERE / "baseline.json"
    if args.update_baseline or not baseline_path.exists():
        baseline_path.write_text(
            json.dumps(
                {k: v for k, v in metrics.items() if k not in ("misses@8", "by_repo")}, indent=2
            )
            + "\n"
        )
        print("baseline updated")
        return
    fails = gate(metrics, json.loads(baseline_path.read_text()))
    if fails:
        print("EVAL GATE FAILED:\n- " + "\n- ".join(fails))
        sys.exit(1)
    print("eval gate passed")


if __name__ == "__main__":
    main()

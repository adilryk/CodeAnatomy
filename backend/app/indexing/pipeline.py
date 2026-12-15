"""Index pipeline: fetch → extract → redact → parse → call graph → chunk → embed → summarise.

Runs inside the arq worker (never in the API event loop). Progress is written to the
``snapshots`` row at every stage; failures store a safe, user-facing message.
"""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.core.errors import AppError
from app.core.logging import get_logger
from app.indexing.chunker import ChunkDraft, chunk_parsed_file, chunk_text_file
from app.indexing.embedder import Embedder
from app.indexing.summarizer import RepoFacts, SymbolInfo, suggested_questions, summarize
from app.ingestion.extract import ExtractReport, UnsafeArchiveError, safe_extract
from app.ingestion.filters import SUPPORTED_CODE, is_code_language
from app.ingestion.github import GitHubClient, RepoInfo, RepoRef
from app.ingestion.github_app import installation_token
from app.llm.client import CallOptions, LLMClient
from app.models import Chunk, Edge, EmbeddingCache, File, Repo, Snapshot, Symbol
from app.parsing import parse_source_files
from app.parsing.callgraph import build_call_graph
from app.parsing.symbols import ParsedFile
from app.security.limits import IngestLimits
from app.security.redact import redact

log = get_logger(__name__)
SourceLoader = Callable[[Snapshot, Repo], Awaitable[ExtractReport]]
INSERT_BATCH = 1000


@dataclass
class IndexDeps:
    settings: Settings
    sessions: async_sessionmaker[AsyncSession]
    embedder: Embedder
    llm: LLMClient
    http: httpx.AsyncClient


class Progress:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], snapshot_id: uuid.UUID) -> None:
        self._sessions = sessions
        self._id = snapshot_id
        self.stats: dict[str, Any] = {}

    async def __call__(self, stage: str, pct: int, status: str | None = None, **stats: Any) -> None:
        self.stats.update(stats)
        async with self._sessions() as s:
            await s.execute(
                update(Snapshot)
                .where(Snapshot.id == self._id)
                .values(
                    stage=stage, progress=pct, status=status or stage, stats_json=dict(self.stats)
                )
            )
            await s.commit()


async def github_source(deps: IndexDeps) -> SourceLoader:
    async def load(snap: Snapshot, repo: Repo) -> ExtractReport:
        token = deps.settings.github_token or None
        ref = RepoRef(repo.owner, repo.name, snap.commit_sha)
        if repo.visibility == "private":
            token = await installation_token(
                deps.http, deps.settings.github_app_id, deps.settings.github_app_private_key, ref
            )
        gh = GitHubClient(deps.http, token)
        limits = IngestLimits.from_settings(deps.settings)
        info = RepoInfo(
            repo.owner,
            repo.name,
            repo.default_branch or "",
            repo.visibility == "private",
            0,
            snap.commit_sha,
        )
        buf, size = await gh.download_tarball(info, limits.max_download_bytes)
        try:
            return await asyncio.to_thread(safe_extract, buf, size, limits)
        finally:
            buf.close()

    return load


async def index_snapshot(
    snapshot_id: uuid.UUID, deps: IndexDeps, source: SourceLoader | None = None
) -> None:
    progress = Progress(deps.sessions, snapshot_id)
    try:
        await asyncio.wait_for(
            _run(snapshot_id, deps, source, progress), timeout=deps.settings.index_timeout_s
        )
    except AppError as exc:
        await _fail(deps, snapshot_id, exc.code, exc.detail)
    except UnsafeArchiveError as exc:
        await _fail(
            deps,
            snapshot_id,
            "repo_too_large" if "size" in str(exc) else "invalid_request",
            f"The repository archive was rejected: {exc}.",
        )
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        await _fail(
            deps,
            snapshot_id,
            "not_found" if code in (401, 403, 404) else "upstream_error",
            f"GitHub refused the download (HTTP {code}). If the repository is private, "
            "connect the read-only GitHub App and try again.",
        )
    except httpx.HTTPError:
        await _fail(
            deps, snapshot_id, "upstream_error", "Couldn't reach GitHub. Please retry in a minute."
        )
    except TimeoutError:
        await _fail(
            deps, snapshot_id, "repo_too_large", "Indexing took longer than the 10-minute limit."
        )
    except Exception as exc:
        log.exception("index_failed", snapshot_id=str(snapshot_id), error_type=type(exc).__name__)
        await _fail(
            deps, snapshot_id, "internal_error", "Indexing failed unexpectedly. Please retry."
        )


async def _fail(deps: IndexDeps, snapshot_id: uuid.UUID, code: str, message: str) -> None:
    async with deps.sessions() as s:
        snap = await s.get(Snapshot, snapshot_id)
        if snap is not None:
            snap.status = "failed"
            snap.error = message
            snap.stats_json = {**(snap.stats_json or {}), "error_code": code}
            await s.commit()


async def _run(
    snapshot_id: uuid.UUID, deps: IndexDeps, source: SourceLoader | None, progress: Progress
) -> None:
    async with deps.sessions() as s:
        snap = await s.get(Snapshot, snapshot_id)
        if snap is None:
            return
        repo = await s.get(Repo, snap.repo_id)
        assert repo is not None
        s.expunge_all()
    await progress("fetching", 5, status="parsing")
    loader = source or await github_source(deps)
    report = await loader(snap, repo)

    # redact secrets before anything is stored, parsed into chunks or sent to an LLM
    redactions = 0
    for f in report.files:
        r = redact(f.text)
        f.text = r.text
        redactions += r.count
    code_files = [f for f in report.files if is_code_language(f.language)]
    await progress(
        "parsing",
        20,
        status="parsing",
        files=len(report.files),
        code_files=len(code_files),
        redactions=redactions,
        truncated=report.truncated,
        skipped={
            "binary": report.skipped_binary,
            "large": report.skipped_large,
            "ignored": report.skipped_ignored,
            "links": report.skipped_links,
        },
    )
    if not code_files:
        raise AppError(
            "unsupported_language",
            f"No supported source files found. Supported: {', '.join(SUPPORTED_CODE)}.",
        )

    parsed = await asyncio.to_thread(parse_source_files, report.files)
    graph = await asyncio.to_thread(build_call_graph, parsed)
    languages: Counter[str] = Counter()
    for pf in parsed:
        languages[pf.language] += pf.loc
    await progress(
        "parsing",
        40,
        status="parsing",
        symbols=sum(len(p.symbols) for p in parsed),
        edges=len(graph.edges),
        parse_errors=sum(p.parse_errors for p in parsed),
        languages=dict(languages),
        loc=sum(languages.values()),
        resolved_ratio=round(graph.resolved_ratio, 3),
    )

    async with deps.sessions() as s:
        await _clear(s, snapshot_id)
        file_ids = await _store_files(s, snapshot_id, report)
        sym_ids = await _store_symbols(s, snapshot_id, parsed, file_ids)
        await _store_edges(s, snapshot_id, graph.edges, sym_ids)
        await s.commit()

    # chunk + embed
    drafts: list[ChunkDraft] = []
    by_path = {pf.path: pf for pf in parsed}
    for f in report.files:
        maybe_pf = by_path.get(f.path)
        drafts += (
            chunk_parsed_file(maybe_pf, f.text)
            if maybe_pf
            else chunk_text_file(f.path, f.text, f.language)
        )
    await progress("indexing", 50, status="indexing", chunks=len(drafts))
    vectors = await _embed_with_cache(deps, drafts, progress)
    async with deps.sessions() as s:
        rows = [
            {
                "snapshot_id": snapshot_id,
                "symbol_id": sym_ids.get((d.path, d.symbol_qualified_name or "")),
                "path": d.path,
                "start_line": d.start_line,
                "end_line": d.end_line,
                "symbol_name": d.symbol_qualified_name or d.symbol_name,
                "text": d.text,
                "search_text": d.search_text,
                "tokens": d.tokens,
                "embedding": v,
            }
            for d, v in zip(drafts, vectors, strict=True)
        ]
        for i in range(0, len(rows), INSERT_BATCH):
            await s.execute(insert(Chunk), rows[i : i + INSERT_BATCH])
        await s.commit()

    await progress("summarizing", 88, status="indexing")
    facts = await _facts(deps, snapshot_id, repo, snap, report, parsed, graph.edges, languages)
    opts = CallOptions(user_id=snap.created_by)
    try:
        summary = await summarize(facts, deps.llm, opts)
    except AppError:
        raise
    except Exception as exc:  # summary is best-effort; fall back to the extractive one
        log.warning("summary_failed", error_type=type(exc).__name__)
        from app.indexing.summarizer import extractive_overview

        summary = extractive_overview(facts)
    async with deps.sessions() as s:
        await s.execute(
            update(Snapshot)
            .where(Snapshot.id == snapshot_id)
            .values(
                status="ready",
                stage="ready",
                progress=100,
                summary_md=summary,
                error=None,
                stats_json={
                    **progress.stats,
                    "embedding_model": deps.embedder.model,
                    "suggested_questions": suggested_questions(facts),
                },
            )
        )
        await s.commit()
    log.info(
        "index_ready", snapshot_id=str(snapshot_id), files=len(report.files), chunks=len(drafts)
    )


async def _clear(s: AsyncSession, snapshot_id: uuid.UUID) -> None:
    for model in (Chunk, Edge, Symbol, File):
        await s.execute(delete(model).where(model.snapshot_id == snapshot_id))


async def _store_files(
    s: AsyncSession, snapshot_id: uuid.UUID, report: ExtractReport
) -> dict[str, int]:
    rows = [
        {
            "snapshot_id": snapshot_id,
            "path": f.path,
            "language": f.language,
            "sha": hashlib.sha256(f.text.encode()).hexdigest(),
            "loc": f.text.count("\n") + (0 if f.text.endswith("\n") or not f.text else 1),
            "content": f.text,
        }
        for f in report.files
    ]
    ids: dict[str, int] = {}
    for i in range(0, len(rows), INSERT_BATCH):
        batch = rows[i : i + INSERT_BATCH]
        res = await s.execute(
            insert(File).returning(File.id, File.path, sort_by_parameter_order=True), batch
        )
        ids.update({path: fid for fid, path in res.all()})
    return ids


async def _store_symbols(
    s: AsyncSession, snapshot_id: uuid.UUID, parsed: list[ParsedFile], file_ids: dict[str, int]
) -> dict[tuple[str, str], int]:
    keys: list[tuple[str, str]] = []
    rows: list[dict[str, Any]] = []
    for pf in parsed:
        for sym in pf.symbols:
            keys.append((pf.path, sym.qualified_name))
            rows.append(
                {
                    "file_id": file_ids[pf.path],
                    "snapshot_id": snapshot_id,
                    "name": sym.name[:255],
                    "qualified_name": sym.qualified_name,
                    "kind": sym.kind,
                    "start_line": sym.start_line,
                    "end_line": sym.end_line,
                    "signature": sym.signature,
                    "docstring": sym.docstring,
                }
            )
    ids: dict[tuple[str, str], int] = {}
    for i in range(0, len(rows), INSERT_BATCH):
        res = await s.execute(
            insert(Symbol).returning(Symbol.id, sort_by_parameter_order=True),
            rows[i : i + INSERT_BATCH],
        )
        for key, (sid,) in zip(keys[i : i + INSERT_BATCH], res.all(), strict=True):
            ids.setdefault(key, sid)
    return ids


async def _store_edges(
    s: AsyncSession, snapshot_id: uuid.UUID, edges: list[Any], sym_ids: dict[tuple[str, str], int]
) -> None:
    rows = [
        {
            "snapshot_id": snapshot_id,
            "caller_symbol_id": sym_ids.get(e.caller),
            "callee_symbol_id": sym_ids.get(e.callee) if e.callee else None,
            "callee_name": e.callee_name[:500],
            "kind": e.kind,
            "line": e.line,
        }
        for e in edges
    ]
    for i in range(0, len(rows), INSERT_BATCH):
        await s.execute(insert(Edge), rows[i : i + INSERT_BATCH])


async def _embed_with_cache(
    deps: IndexDeps, drafts: list[ChunkDraft], progress: Progress
) -> list[list[float] | None]:
    model = deps.embedder.model
    shas = [hashlib.sha256(d.embed_text.encode()).hexdigest() for d in drafts]
    cached: dict[str, list[float]] = {}
    async with deps.sessions() as s:
        uniq = list(set(shas))
        for i in range(0, len(uniq), 5000):
            res = await s.execute(
                select(EmbeddingCache.text_sha, EmbeddingCache.embedding).where(
                    EmbeddingCache.model == model, EmbeddingCache.text_sha.in_(uniq[i : i + 5000])
                )
            )
            cached.update({sha: list(emb) for sha, emb in res.all()})
    todo = [(sha, d.embed_text) for sha, d in zip(shas, drafts, strict=True) if sha not in cached]
    todo = list(dict(todo).items())
    step = 256
    for i in range(0, len(todo), step):
        batch = todo[i : i + step]
        vecs = await deps.embedder.embed([t for _, t in batch])
        new = {sha: v for (sha, _), v in zip(batch, vecs, strict=True)}
        cached.update(new)
        async with deps.sessions() as s:
            from sqlalchemy.dialects.postgresql import insert as pg_insert

            await s.execute(
                pg_insert(EmbeddingCache)
                .values([{"text_sha": k, "model": model, "embedding": v} for k, v in new.items()])
                .on_conflict_do_nothing()
            )
            await s.commit()
        await progress(
            "indexing", 50 + int(35 * min(1.0, (i + step) / max(1, len(todo)))), status="indexing"
        )
    return [cached.get(sha) for sha in shas]


async def _facts(
    deps: IndexDeps,
    snapshot_id: uuid.UUID,
    repo: Repo,
    snap: Snapshot,
    report: ExtractReport,
    parsed: list[ParsedFile],
    edges: list[Any],
    languages: Counter[str],
) -> RepoFacts:
    callers: Counter[tuple[str, str]] = Counter()
    callees: Counter[tuple[str, str]] = Counter()
    file_edges: set[tuple[str, str]] = set()
    for e in edges:
        if e.kind == "call" and e.callee:
            callers[e.callee] += 1
            callees[e.caller] += 1
        if e.kind == "import" and e.callee:
            file_edges.add((e.caller[0], e.callee[0]))
    readme = next(
        (f.text for f in report.files if f.path.lower() in ("readme.md", "readme.rst", "readme")),
        None,
    )
    async with deps.sessions() as s:
        res = await s.execute(
            select(Symbol.id, File.path, Symbol.qualified_name)
            .join(File, File.id == Symbol.file_id)
            .where(Symbol.snapshot_id == snapshot_id)
        )
        ids = {(p, q): i for i, p, q in res.all()}
    syms: list[SymbolInfo] = []
    seen: defaultdict[str, int] = defaultdict(int)
    for pf in parsed:
        for sym in pf.symbols:
            key = (pf.path, sym.qualified_name)
            seen[pf.path] += 1
            syms.append(
                SymbolInfo(
                    ids.get(key, 0),
                    pf.path,
                    sym.name,
                    sym.qualified_name,
                    sym.kind,
                    sym.start_line,
                    sym.end_line,
                    sym.signature,
                    sym.docstring,
                    callers[key] + callees[key],
                    callers[key],
                    callees[key],
                )
            )
    return RepoFacts(
        f"{repo.owner}/{repo.name}",
        snap.commit_sha,
        dict(languages),
        len(report.files),
        readme,
        syms,
        file_edges=file_edges,
    )

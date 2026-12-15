# Changelog
All notable changes are documented here ([Keep a Changelog](https://keepachangelog.com/en/1.1.0/), [SemVer](https://semver.org/)).

## [Unreleased]
### Added
- Production deployment: `docker-compose.prod.yml` (Caddy with automatic HTTPS, API/DB/Redis private), `Caddyfile`, `scripts/deploy-oracle.sh` one-shot server setup, and `docs/DEPLOY.md` (Oracle Cloud Always Free + DuckDNS).
- Windows support for running the backend outside Docker (`app/core/winloop.py`).
- Eval set grows to 105 questions with three real repositories pinned by commit (itsdangerous, ky, gorilla/mux); per-repo metrics in eval reports.
- README demo GIF.
### Changed
- Project renamed from CodeViva to CodeAnatomy. Internal identifiers (database, Compose project and package names) keep the old name so existing data still works.
### Fixed
- Frontend Docker build no longer depends on Corepack (Node 22.12's Corepack rejects npm's new signing keys).
- An empty `OPENAI_API_KEY=` (as shipped in `.env.example`) no longer disables offline mode.
- Go files in a repository root now share their package, so cross-file calls resolve (e.g. gorilla/mux `ServeHTTP → Match`).
- Python `@overload` stubs are no longer indexed as separate symbols; signatures drop trailing comments.
- Retrieval: test files are excluded unless the question is about tests; doc comments above Go/Java/C/JS functions are indexed; light stemming in keyword search; import blocks no longer outrank definitions.
- Examiner: picks substantial functions over tiny helpers, one question per topic; RST markup stripped from rubric points and model answers.
- Offline grading counts a rubric point at exactly one-third keyword overlap.
- gitleaks allowlist covers the integration test's fake secrets.

## [0.1.0] - 2026-12-02
### Added
- Ingestion: GitHub URL parsing, commit resolution, size-limited tarball streaming, safe in-memory extraction (traversal / links / devices / zip-bomb guards), file filters.
- Parsing: Tree-sitter extractors for Python, JavaScript/TypeScript/TSX, Java, Go, C/C++; best-effort call graph with import resolution, inheritance edges and explicit unresolved calls.
- Indexing: symbol-level chunker, LiteLLM embeddings with cache, hash-embedding offline fallback, Postgres FTS + pgvector HNSW, map-reduce overview summariser, suggested questions.
- Retrieval: vector + FTS fused with RRF, exact path/symbol boosts, call-graph expansion, 12k-token cap.
- Agents (LangGraph): router, retriever, deterministic tracer, streaming explainer, programmatic citation verifier with retry loop; examiner and rubric grader.
- API: repos/snapshots/tree/files/symbols/summary, SSE chat, trace, viva, exports (study guide, viva report, Anki CSV), usage, delete-my-data; RFC 7807 errors; Redis token-bucket rate limits; per-user daily budget; kill switch; BYOK.
- Frontend: landing with live indexing progress, three-pane workspace (resizable, tablet drawer, mobile tabs), citation chips → Monaco highlight, trace stepper, quick jump (Ctrl/Cmd+K), viva session + report, settings (BYOK, usage, sign-in, delete data), dark mode.
- Guardrails: secret redaction everywhere, `<repo_content>` wrapping with tag neutralisation, security headers, self-hosted Monaco with a strict CSP.
- Tooling: Docker images + Compose, CI (lint/type/test/eval gate/e2e), security workflow (gitleaks, pip-audit, pnpm audit, Trivy, CodeQL), release workflow to GHCR, Dependabot, pre-commit.

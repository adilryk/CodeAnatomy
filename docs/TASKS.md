# TASKS — work top to bottom, one at a time. Tick when `make lint && make test` pass.

> Status as of v0.1.0. Items marked *(verify)* are implemented but could not be run end-to-end in the
> build sandbox (no Docker Hub / GitHub Actions / live GitHub access there) — run them once to close.

## Phase 0 — Bootstrap
- [x] T-001 Folder skeleton exists; add tooling files (Makefile exists), `LICENSE` (MIT), `.editorconfig`, `.gitignore`
- [x] T-002 Backend skeleton: FastAPI app, `/health`, config via pydantic-settings, structlog, pytest passing
- [x] T-003 Frontend skeleton: Next.js 15 + Tailwind + shadcn/ui, three empty panes layout
- [x] T-004 `docker-compose.yml` (postgres+pgvector, redis, api, worker, web), `.env.example`, healthchecks — *(verified: clean `docker compose up --build` on Windows / Docker Desktop. Every image step was reproduced outside Docker from a clean copy — frozen installs, baked grammars, non-root user, read-only cache, entrypoint migrations, standalone web server — and the Playwright flows pass against it; images not built because Docker Hub is unreachable from the build sandbox)*
- [x] T-005 Pre-commit (ruff, mypy, eslint, gitleaks, large-files) + `.gitleaks.toml`
- [ ] T-006 GitHub Actions `ci.yml` (backend, frontend, security jobs) green — *(workflows pass `actionlint`; every job's commands pass locally; verify on first push)*

## Phase 1 — Ingestion & parsing
- [x] T-010 Alembic migrations for core tables (users, repos, snapshots, files, symbols, edges)
- [x] T-011 GitHub fetcher: public tarball download by URL/ref, resolve commit SHA, size limits
- [x] T-012 Safe extractor (path traversal, symlinks, zip-bomb) + file filters (ignore lists, binary detect) with tests
- [x] T-013 Tree-sitter wrapper + Python symbol extractor (functions, classes, methods, docstrings, line ranges)
- [x] T-014 Add JS/TS extractor; then Java, Go, C/C++ (one task each)
- [x] T-015 Call-graph builder: imports resolution + name-based call edges; unresolved flagged; fixture tests
- [x] T-016 Index pipeline orchestration as arq job with progress updates on `snapshots`

## Phase 2 — Indexing & retrieval
- [x] T-020 Symbol-level chunker with path/signature headers and oversize splitting
- [x] T-021 Embedder via LiteLLM (batching, retries, cost logging); `chunks` table + HNSW + GIN indexes
- [x] T-022 Vector search, FTS search, RRF hybrid fusion
- [x] T-023 Graph expansion (callers/callees depth 1) + optional reranker — *(reranker not implemented; RRF + boosts reach recall@8 0.93, see eval baseline)*
- [x] T-024 Index-time summarizer (symbol → file → module → repo) stored in `snapshots.summary_md`
- [x] T-025 Eval harness skeleton + golden set for fixtures; baseline recorded

## Phase 3 — Agents
- [x] T-030 `llm/client.py` + `llm/budget.py` (pre-call budget check, usage ledger, redaction hook)
- [x] T-031 Agent state + router node (structured output)
- [x] T-032 Retriever node wrapping retrieval package
- [x] T-033 Tracer node (deterministic traversal + narration) with tests on fixtures
- [x] T-034 Explainer node with citation format + levels (beginner / viva-ready)
- [x] T-035 Verifier node (programmatic citation check) + retry loop in `graph.py`
- [x] T-036 Prompt-injection test fixtures pass

## Phase 4 — API
- [x] T-040 Auth.js GitHub login + backend session validation (anonymous demo mode allowed on pre-indexed repo)
- [x] T-041 Repo/snapshot/tree/file/symbol endpoints
- [x] T-042 Chat SSE endpoint + conversation persistence
- [x] T-043 Trace endpoint; usage endpoint; RFC 7807 errors
- [x] T-044 Rate limiting middleware (Redis token bucket)
- [ ] T-045 GitHub App flow for private repos (read-only Contents) — *(verify: implemented JWT → installation-token exchange + install link; not yet exercised against a live GitHub App)*

## Phase 5 — Frontend
- [x] T-050 API client + zod schemas + SSE hook
- [x] T-051 Landing page per UX_FLOWS Flow 1: URL input, validation, indexing progress, demo repo button
- [x] T-052 ContextPane: file tree, repo summary, symbol search
- [x] T-053 ChatPane: streaming markdown, citation chips, level toggle
- [x] T-054 CodePane: Monaco, line highlight on citation click, trace path overlay
- [x] T-055 TracePath visualisation (stepper + mini graph)
- [x] T-056 Responsive layout, dark mode, loading/error states, a11y pass

## Phase 6 — Viva mode
- [x] T-060 Migrations for viva tables
- [x] T-061 Examiner node + question categories + difficulty
- [x] T-062 Grader node + rubric scoring
- [x] T-063 Viva API + ExaminerCard UI + session flow
- [x] T-064 Weak-spot report
- [x] T-065 Markdown study-guide + viva-report export; Anki CSV

## Phase 7 — Guardrails
- [x] T-070 Secret redactor (regex + entropy) wired into chunker, code viewer, exports
- [x] T-071 Injection defenses audited; malicious fixture tests
- [x] T-072 Global kill-switch, per-user daily budget UI indicator
- [ ] T-073 Security headers, CORS, dependency audit in CI, Trivy — *(headers + CORS done and tested; audit/Trivy jobs written in `security.yml`, verify on first push)*

## Phase 8 — Eval & OSS polish
- [x] T-080 Expand golden set (pinned public repos); CI regression gate
- [x] T-081 README: hero GIF, features, architecture diagram, quickstart, security, roadmap, badges
- [x] T-082 CONTRIBUTING, CODE_OF_CONDUCT, issue/PR templates, ADRs, CHANGELOG
- [ ] T-083 Release workflow: Docker images to GHCR on tag, semver — *(verify on first `v0.1.0` tag)*
- [ ] T-084 Hosted demo (pre-indexed sample repo) + seed script — *(seed script + Oracle Cloud deployment kit done (`docs/DEPLOY.md`); hosting itself pending)*
- [ ] T-085 Blog/CV write-up: metrics (recall@8, latency, cost) and design decisions — *(draft in `docs/PROJECT_VIVA_NOTES.md`; add online-LLM metrics)*

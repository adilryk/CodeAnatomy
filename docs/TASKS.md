# TASKS — work top to bottom, one at a time. Tick when `make lint && make test` pass.

## Phase 0 — Bootstrap
- [x] T-001 Folder skeleton exists; add tooling files (Makefile exists), `LICENSE` (MIT), `.editorconfig`, `.gitignore`
- [ ] T-002 Backend skeleton: FastAPI app, `/health`, config via pydantic-settings, structlog, pytest passing
- [ ] T-003 Frontend skeleton: Next.js 15 + Tailwind + shadcn/ui, three empty panes layout
- [ ] T-004 `docker-compose.yml` (postgres+pgvector, redis, api, worker, web), `.env.example`, healthchecks
- [ ] T-005 Pre-commit (ruff, mypy, eslint, gitleaks, large-files) + `.gitleaks.toml`
- [ ] T-006 GitHub Actions `ci.yml` (backend, frontend, security jobs) green

## Phase 1 — Ingestion & parsing
- [ ] T-010 Alembic migrations for core tables (users, repos, snapshots, files, symbols, edges)
- [ ] T-011 GitHub fetcher: public tarball download by URL/ref, resolve commit SHA, size limits
- [ ] T-012 Safe extractor (path traversal, symlinks, zip-bomb) + file filters (ignore lists, binary detect) with tests
- [ ] T-013 Tree-sitter wrapper + Python symbol extractor (functions, classes, methods, docstrings, line ranges)
- [ ] T-014 Add JS/TS extractor; then Java, Go, C/C++ (one task each)
- [ ] T-015 Call-graph builder: imports resolution + name-based call edges; unresolved flagged; fixture tests
- [ ] T-016 Index pipeline orchestration as arq job with progress updates on `snapshots`

## Phase 2 — Indexing & retrieval
- [ ] T-020 Symbol-level chunker with path/signature headers and oversize splitting
- [ ] T-021 Embedder via LiteLLM (batching, retries, cost logging); `chunks` table + HNSW + GIN indexes
- [ ] T-022 Vector search, FTS search, RRF hybrid fusion
- [ ] T-023 Graph expansion (callers/callees depth 1) + optional reranker
- [ ] T-024 Index-time summarizer (symbol → file → module → repo) stored in `snapshots.summary_md`
- [ ] T-025 Eval harness skeleton + golden set for fixtures; baseline recorded

## Phase 3 — Agents
- [ ] T-030 `llm/client.py` + `llm/budget.py` (pre-call budget check, usage ledger, redaction hook)
- [ ] T-031 Agent state + router node (structured output)
- [ ] T-032 Retriever node wrapping retrieval package
- [ ] T-033 Tracer node (deterministic traversal + narration) with tests on fixtures
- [ ] T-034 Explainer node with citation format + levels (beginner / viva-ready)
- [ ] T-035 Verifier node (programmatic citation check) + retry loop in `graph.py`
- [ ] T-036 Prompt-injection test fixtures pass

## Phase 4 — API
- [ ] T-040 Auth.js GitHub login + backend session validation (anonymous demo mode allowed on pre-indexed repo)
- [ ] T-041 Repo/snapshot/tree/file/symbol endpoints
- [ ] T-042 Chat SSE endpoint + conversation persistence
- [ ] T-043 Trace endpoint; usage endpoint; RFC 7807 errors
- [ ] T-044 Rate limiting middleware (Redis token bucket)
- [ ] T-045 GitHub App flow for private repos (read-only Contents)

## Phase 5 — Frontend
- [ ] T-050 API client + zod schemas + SSE hook
- [ ] T-051 Landing page per UX_FLOWS Flow 1: URL input, validation, indexing progress, demo repo button
- [ ] T-052 ContextPane: file tree, repo summary, symbol search
- [ ] T-053 ChatPane: streaming markdown, citation chips, level toggle
- [ ] T-054 CodePane: Monaco, line highlight on citation click, trace path overlay
- [ ] T-055 TracePath visualisation (stepper + mini graph)
- [ ] T-056 Responsive layout, dark mode, loading/error states, a11y pass

## Phase 6 — Viva mode
- [ ] T-060 Migrations for viva tables
- [ ] T-061 Examiner node + question categories + difficulty
- [ ] T-062 Grader node + rubric scoring
- [ ] T-063 Viva API + ExaminerCard UI + session flow
- [ ] T-064 Weak-spot report
- [ ] T-065 Markdown study-guide + viva-report export; Anki CSV

## Phase 7 — Guardrails
- [ ] T-070 Secret redactor (regex + entropy) wired into chunker, code viewer, exports
- [ ] T-071 Injection defenses audited; malicious fixture tests
- [ ] T-072 Global kill-switch, per-user daily budget UI indicator
- [ ] T-073 Security headers, CORS, dependency audit in CI, Trivy

## Phase 8 — Eval & OSS polish
- [ ] T-080 Expand golden set (pinned public repos); CI regression gate
- [ ] T-081 README: hero GIF, features, architecture diagram, quickstart, security, roadmap, badges
- [ ] T-082 CONTRIBUTING, CODE_OF_CONDUCT, issue/PR templates, ADRs, CHANGELOG
- [ ] T-083 Release workflow: Docker images to GHCR on tag, semver
- [ ] T-084 Hosted demo (pre-indexed sample repo) + seed script
- [ ] T-085 Blog/CV write-up: metrics (recall@8, latency, cost) and design decisions

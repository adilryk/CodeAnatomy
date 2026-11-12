# MASTERPLAN

## Goal
Paste a GitHub repo URL → get a navigable, plain-English understanding of the code with cited answers, execution-path tracing, and a viva examiner mode with Markdown study-guide export. Must be open-source-ready (Docker, CI, README) to impress recruiters.

## Success criteria
- Index a 50k-LOC repo in < 3 min on a laptop
- ≥ 90% of answers have valid citations (verifier pass rate); retrieval recall@8 ≥ 0.8 on the eval set
- `git clone && cp .env.example .env && docker compose up` yields a working app
- Per-user token budget enforced; zero secrets in git history
- Hosted demo with a pre-indexed sample repo (no login needed)

## Phases
| # | Phase | Output | Exit criteria |
|---|-------|--------|---------------|
| 0 | Bootstrap | Monorepo, tooling, CI, Compose skeleton | CI green on empty app; `make dev` boots all services |
| 1 | Ingestion & parsing | GitHub fetch, file filter, Tree-sitter symbols, call graph | Parser tests pass on fixture repos; symbols + edges stored |
| 2 | Indexing & retrieval | Symbol-level chunks, embeddings, FTS, hybrid RRF retrieval | recall@8 ≥ 0.8 on eval set |
| 3 | Agent graph | LangGraph: router → retriever → tracer → explainer → verifier | Answers cite valid lines; trace output deterministic for fixtures |
| 4 | API & streaming | REST + SSE endpoints, job status, auth | OpenAPI complete; contract tests pass |
| 5 | Frontend | Three-pane UI: context tree/summary, chat, Monaco viewer with citation jump | Click citation → highlights lines; streaming works |
| 6 | Viva mode | Examiner, grader, weak-spot tracking, Markdown + Anki export | Session of 10 Qs gradable; export file valid |
| 7 | Guardrails | Redaction, injection defense, rate/budget limits, size limits | Security test suite passes (see SECURITY.md) |
| 8 | Eval & OSS polish | Eval harness, README, demo GIF, CONTRIBUTING, licenses, release | Checklist in TASKS.md Phase 8 complete |

## Order of risk
Hardest first inside each phase: call-graph accuracy (P1), retrieval quality (P2), citation verification (P3). Cut scope in this order if time runs out: Anki export → voice mode → multi-language beyond Python/JS/TS → hosted demo.

## Suggested timeline (solo, part-time)
P0–P1: week 1 · P2: week 2 · P3: weeks 3 · P4–P5: weeks 4–5 · P6: week 5 · P7–P8: week 6.

## Out of scope (v1)
Running/executing analyzed code, PR review, editing repos, multi-repo comparison, billing.

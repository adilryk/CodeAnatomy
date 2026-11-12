# TESTING

## Layers
- **Unit** (`pytest`): parsers per language, symbol extraction, call-graph resolution, chunker, RRF fusion, redactor, rate limiter, budget, citation verifier
- **Integration**: ingestion → index → retrieve against Postgres in Testcontainers; API contract tests with `httpx`; mock LLM via LiteLLM mock provider
- **Frontend**: `vitest` + Testing Library for components; Playwright e2e for happy path (paste URL → chat → click citation → viva)
- **Security tests**: malicious fixture repos (path traversal tar, symlink escape, injection README, fake secrets)

## Fixtures
`backend/tests/fixtures/repos/` — 3 tiny repos (Python Flask app, TS Express app, mixed) with a hand-written `expected_symbols.json`, `expected_edges.json`.

## Eval harness (`make eval`)
`backend/tests/eval/golden.jsonl`: 40+ questions per fixture/pinned public repo with gold file:line citations.
Metrics: retrieval recall@k, MRR, citation-valid rate, groundedness (LLM-judge, sampled), latency p50/p95, cost/answer. Fail CI if recall@8 or citation-valid drop > 5% vs baseline stored in `eval/baseline.json`.

## CI (`.github/workflows/ci.yml`)
Jobs: `backend` (ruff, mypy, pytest + coverage ≥ 80%), `frontend` (eslint, tsc, vitest, build), `e2e` (compose up + Playwright), `security` (gitleaks, pip-audit, pnpm audit, Trivy image scan), `docker` (build + push on tag). Cache uv and pnpm.

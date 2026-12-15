# TESTING

## Layers
- **Unit** (`pytest`): parsers per language, symbol extraction, call-graph resolution, chunker, RRF fusion, redactor, rate limiter, budget, citation verifier
- **Integration**: ingestion → index → retrieve against Postgres in Testcontainers; API contract tests with `httpx`; mock LLM via LiteLLM mock provider
- **Frontend**: `vitest` + Testing Library for components; Playwright e2e for happy path (paste URL → chat → click citation → viva)
- **Security tests**: malicious fixture repos (path traversal tar, symlink escape, injection README, fake secrets)

## Running
```
cd backend && uv run pytest                      # unit + integration (integration needs Postgres+pgvector & Redis;
                                                 #   TEST_DATABASE_URL / TEST_REDIS_URL, skipped if unreachable)
cd frontend && pnpm test                         # vitest
make dev && cd frontend && pnpm e2e              # Playwright (demo repo via GitHub)
E2E_SNAPSHOT_ID=<uuid> pnpm e2e                  # reuse an indexed snapshot (e.g. from `seed_demo.py --path`)
make eval                                        # eval harness + gate; `--update-baseline` to accept new numbers
```

## Fixtures
`backend/tests/fixtures/repos/` — 3 tiny repos (Python Flask app, TS Express app, mixed Go/Java/C + malicious README + fake secrets). Golden `expected_symbols.json` / `expected_edges.json` live in `tests/fixtures/expected/<repo>/`; regenerate with `uv run python -m tests.fixtures.gen_expected` and review the diff by hand.

## Eval harness (`make eval`)
`backend/tests/eval/golden.jsonl`: 105 questions with gold file:line ranges — 60 over the fixtures and 45 over real repos pinned in `tests/eval/pinned_repos.json` (shallow-cloned into `tests/eval/.cache/`, SHA-verified, never executed).
Metrics: retrieval recall@k, MRR, citation-valid rate, groundedness (LLM-judge, sampled), latency p50/p95, cost/answer. Fail CI if recall@8 or citation-valid drop > 5% vs baseline stored in `eval/baseline.json`.

## CI (`.github/workflows/ci.yml`)
Jobs: `backend` (ruff, mypy, pytest + coverage ≥ 80%), `frontend` (eslint, tsc, vitest, build), `e2e` (compose up + Playwright), `security` (gitleaks, pip-audit, pnpm audit, Trivy image scan), `docker` (build + push on tag). Cache uv and pnpm.

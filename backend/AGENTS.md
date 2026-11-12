# backend/AGENTS.md — Python API, workers, agents
Read the root `AGENTS.md` first; this file adds backend-specific rules. Skills: `fastapi-backend`, `tree-sitter-parsing`, `hybrid-retrieval`, `langgraph-agents`, `security-guardrails`, `viva-examiner`.

## Commands (run from `backend/`)
```
uv sync                       # install
uv run pytest -q              # tests
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict app
uv run alembic upgrade head   # migrate
uv run uvicorn app.main:app --reload
uv run arq app.workers.arq_worker.WorkerSettings
```

## Layout
`app/api` routers · `app/core` db/redis/logging/errors · `app/models` ORM · `app/schemas` Pydantic · `app/ingestion` GitHub fetch + safe extract · `app/parsing` Tree-sitter · `app/indexing` chunk/embed/summarize · `app/retrieval` vector+FTS+RRF · `app/agents` LangGraph · `app/llm` client+budget · `app/security` redact/injection/limits · `app/export` md/anki · `app/workers` arq tasks.

## Rules
- Routers are thin; logic lives in services/modules. Inject deps with `Depends`.
- All LLM calls via `app/llm/client.py`. All repo text passes `security/redact.py` before storage/LLM.
- `mypy --strict` clean; ruff clean; coverage ≥ 80%.
- New env var → `config.py` + `../.env.example`. New table → one reviewed Alembic migration.
- Tests: unit (no I/O), integration (Testcontainers), eval (`tests/eval`). Never call real LLMs in tests.
- Log with `structlog`; never log tokens, repo contents or user code.

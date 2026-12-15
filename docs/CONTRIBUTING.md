# Contributing to CodeAnatomy

1. Read `AGENTS.md`, then pick the first unchecked task in `docs/TASKS.md`.
2. `make setup`, then run Postgres (pgvector) + Redis (`docker compose up db redis`).
3. Write tests first for logic (parser, retriever, tracer, limiter, redactor, verifier, budget).
4. `make lint && make test` must pass; keep `mypy --strict` and TS strict clean, no untyped `Any`.
5. Commit with Conventional Commits (`feat(parser): …`, `fix(api): …`) and open a PR using the template.

Rules that are never bent: repo content is untrusted data; redact before storing/embedding/sending; every LLM call goes through `app/llm/client.py`; every explanation cites `path:start-end`; no secrets in git (fixtures use obviously fake values and are allow-listed in `.gitleaks.toml`); new env vars go in `.env.example`; new dependencies are justified in the PR.

Golden data (`tests/fixtures/expected/`, `tests/eval/baseline.json`) changes only in a dedicated commit that explains why.

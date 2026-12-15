.PHONY: setup dev test lint fmt eval migrate seed-demo e2e clean

setup:            ## install backend + frontend deps and git hooks
	cd backend && uv sync
	cd frontend && pnpm install
	pre-commit install --hook-type pre-commit --hook-type commit-msg || echo "pre-commit not installed (pip install pre-commit)"

dev:              ## db, redis, api, worker, web via Docker Compose
	docker compose up --build

test:             ## pytest (integration tests need Postgres+Redis, else skipped) + vitest
	cd backend && uv run pytest
	cd frontend && pnpm test

lint:             ## ruff, mypy --strict, eslint, tsc --noEmit
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy --strict app
	cd frontend && pnpm lint && pnpm tsc --noEmit

fmt:
	cd backend && uv run ruff format . && uv run ruff check --fix .

eval:             ## retrieval/answer eval harness + regression gate (see docs/TESTING.md)
	cd backend && uv run python ../scripts/eval.py

migrate:
	cd backend && uv run alembic upgrade head

seed-demo:        ## index the demo repo (DEMO_REPO_URL) so visitors don't wait
	cd backend && uv run python ../scripts/seed_demo.py

e2e:              ## Playwright against a running stack (make dev)
	cd frontend && pnpm e2e

clean:
	docker compose down -v
	rm -rf backend/.pytest_cache backend/.mypy_cache backend/.ruff_cache frontend/.next frontend/public/monaco

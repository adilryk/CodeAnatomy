# CodeViva

> Understand any GitHub repo in plain English — trace execution paths, get cited answers, and rehearse your viva with an AI examiner.

![CI](https://img.shields.io/badge/CI-GitHub_Actions-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green) ![Python 3.12](https://img.shields.io/badge/python-3.12-blue) ![Next.js 15](https://img.shields.io/badge/Next.js-15-black)

![CodeViva demo: paste a repo URL, ask a question, click a citation, trace a call path, answer a viva question](docs/assets/codeviva-demo.gif)

<sub>Recorded in offline mode (no LLM key) on pallets/itsdangerous 2.2.0. With an LLM key, answers are written prose instead of extracted snippets.</sub>

## Features
- **Three-pane workspace** — file tree / overview / symbols · streaming chat · read-only Monaco code viewer.
- **Cited answers you can trust** — every claim cites `path:start-end`; a verifier checks each citation against the code (files exist, lines in range, identifiers really appear there) and retries before you see it.
- **Execution-path tracing** — deterministic DFS over a Tree-sitter call graph (Python, JS/TS, Java, Go, C/C++); unresolved calls are shown, never invented.
- **Viva examiner mode** — 7 question categories × 3 difficulties, rubric grading, weak-spot report, Markdown study guide/report and Anki export.
- **Guardrails** — read-only GitHub access, secret redaction before anything is stored or sent to an LLM, prompt-injection defences, per-user token budgets and rate limits.
- **Runs with zero keys** — without an LLM key it works in offline mode (extractive answers, hashed embeddings); add a key (server-side or bring-your-own in Settings) for full explanations.

## Quickstart
```bash
git clone <repo> && cd codeviva
cp .env.example .env      # optional: add OPENAI_API_KEY (or set LLM_MODEL=anthropic/... + ANTHROPIC_API_KEY)
docker compose up --build
# open http://localhost:3000 and click "Try a demo repo"
```

Local development without Docker for the app (Postgres 16 + pgvector and Redis still required):
```bash
make setup
cd backend && uv run alembic upgrade head && uv run uvicorn app.main:app --reload    # :8000
cd backend && uv run arq app.workers.arq_worker.WorkerSettings                       # index worker
cd frontend && API_URL=http://localhost:8000 pnpm dev                                # :3000
```

## Deploy (free)
Run it 24/7 on an Oracle Cloud Always Free server with a free DuckDNS domain and automatic HTTPS:
```bash
bash scripts/deploy-oracle.sh   # on the server, from the repo root
```
Step-by-step guide: [`docs/DEPLOY.md`](docs/DEPLOY.md). Production uses `docker-compose.prod.yml`: Caddy in front, only ports 80/443 public.

## Architecture
```mermaid
flowchart LR
  U[Browser: Next.js 3-pane] -- same-origin /api/proxy --> P[Next.js proxy]
  P -- REST/SSE + identity --> API[FastAPI]
  API --> PG[(Postgres + pgvector + FTS)]
  API --> R[(Redis)]
  API -- enqueue --> W[arq Worker]
  W --> GH[GitHub tarball]
  W --> TS[Tree-sitter parser + call graph]
  W --> EMB[Embeddings]
  W --> PG
  API --> LG[LangGraph agents] --> LLM[LiteLLM → provider]
```

Chat agent graph (`backend/app/agents/graph.py`):
```mermaid
flowchart LR
  S((start)) --> router --> retriever
  retriever -->|intent = trace| tracer --> explainer
  retriever -->|otherwise| explainer
  explainer --> verifier
  verifier -->|pass| E((end))
  verifier -->|fail, retries < 2| retriever
  verifier -->|fail twice| L((end: low-confidence banner))
```

Details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · [`docs/AGENT_GRAPH.md`](docs/AGENT_GRAPH.md) · [`docs/API_SPEC.md`](docs/API_SPEC.md) · ADRs in [`docs/adr/`](docs/adr/).

## Results (measured)
Eval harness: `make eval` — 105 hand-labelled questions with gold `path:start-end` ranges over three fixture repos **and three real repositories pinned by commit** (pallets/itsdangerous 2.2.0 · Python, sindresorhus/ky v1.7.2 · TypeScript, gorilla/mux v1.8.1 · Go). Offline mode with hashed embeddings, so these are a floor: real embeddings should do better on paraphrased questions.

| metric (all 105) | value |
|---|---|
| retrieval recall@8 | **0.905** |
| retrieval recall@3 | 0.80 |
| MRR | 0.72 |
| citation-valid answers | **100 %** |
| latency p50 / p95 (retrieval + answer, offline) | 39 ms / 61 ms |
| cost per answer (offline) | $0 |

| repo | questions | recall@8 | citation-valid |
|---|---|---|---|
| fixture: flask_app (Python) | 40 | 0.975 | 100 % |
| fixture: ts_express (TS) | 15 | 1.00 | 100 % |
| fixture: mixed (Go/Java/C) | 5 | 0.80 | 100 % |
| pallets/itsdangerous | 20 | 0.95 | 100 % |
| sindresorhus/ky | 12 | 0.83 | 100 % |
| gorilla/mux | 13 | 0.62 | 100 % |

Tests: 100 backend (85 unit + 15 integration against real Postgres/pgvector + Redis, 87 % coverage) · 17 frontend unit · 3 Playwright acceptance flows (passing against a clean-copy production build). Indexing this project's own backend (76 files, 7.6k LOC) takes ~4 s offline.

## Security
Public repos need no auth; private repos use a GitHub App with **only** `Contents: read` + `Metadata: read`. Tarballs are streamed and checked (path traversal, links, devices, zip-bombs, size caps) and never executed. Secrets are redacted (pattern + entropy) before storage, embedding, LLM calls, the code viewer and exports — line counts are preserved so citations stay valid. Repo text is wrapped in `<repo_content>` delimiters and treated as data; agents have no side-effecting tools. Budgets are checked **before** every LLM call. See [`docs/SECURITY.md`](docs/SECURITY.md).

## Configuration
All settings live in [`.env.example`](.env.example). Key ones: `LLM_MODEL` (any LiteLLM model), `EMBEDDING_MODEL` (`text-embedding-3-small` or `hash`), `DAILY_TOKEN_BUDGET`, `GLOBAL_KILL_SWITCH`, `AUTH_SECRET` + `GITHUB_CLIENT_ID/SECRET` (optional sign-in), `GITHUB_APP_*` (optional private repos).

## Roadmap
Pinned public repos in the eval set · optional reranker · hosted demo · voice mode · more languages (Rust, C#, Ruby).

## Contributing
See [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md). Work is tracked task-by-task in [`docs/TASKS.md`](docs/TASKS.md).

## Academic integrity
Built for understanding your own work. You are responsible for following your institution's rules.

## License
MIT

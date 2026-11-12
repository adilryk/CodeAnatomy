# ARCHITECTURE

```mermaid
flowchart LR
  U[Browser: Next.js 3-pane] -- REST/SSE --> API[FastAPI]
  API --> PG[(Postgres + pgvector + FTS)]
  API --> R[(Redis)]
  API -- enqueue --> W[arq Worker]
  W --> GH[GitHub API / tarball]
  W --> TS[Tree-sitter parser]
  W --> EMB[Embedding model]
  W --> PG
  API --> LG[LangGraph agents] --> LLM[LiteLLM -> provider]
  LG --> PG
```

## Repository layout
```
codeviva/
├─ .commandcode/skills/  (11 agent skills, see AGENTS.md)
├─ AGENTS.md  CLAUDE.md  README.md  LICENSE  Makefile  docker-compose.yml  .env.example
├─ .pre-commit-config.yaml  .gitleaks.toml  .editorconfig
├─ .github/
│  ├─ workflows/ci.yml  security.yml  release.yml
│  ├─ ISSUE_TEMPLATE/  PULL_REQUEST_TEMPLATE.md  dependabot.yml
├─ docs/ (incl. UX_FLOWS.md)
│  ├─ MASTERPLAN.md ARCHITECTURE.md AGENT_GRAPH.md API_SPEC.md SECURITY.md
│  ├─ VIVA_MODE.md TESTING.md TASKS.md OPEN_QUESTIONS.md CONTRIBUTING.md
│  └─ adr/0001-pgvector-over-dedicated-vector-db.md
├─ backend/
│  ├─ pyproject.toml  Dockerfile  alembic.ini
│  ├─ migrations/
│  ├─ app/
│  │  ├─ main.py  config.py  deps.py
│  │  ├─ api/            (routers: repos, chat, viva, export, auth, health)
│  │  ├─ core/           (db.py, redis.py, logging.py, errors.py)
│  │  ├─ models/         (SQLAlchemy)   schemas/ (Pydantic)
│  │  ├─ ingestion/      (github.py, filters.py, snapshot.py)
│  │  ├─ parsing/        (treesitter.py, languages/, symbols.py, callgraph.py)
│  │  ├─ indexing/       (chunker.py, embedder.py, summarizer.py, pipeline.py)
│  │  ├─ retrieval/      (vector.py, fts.py, hybrid.py, graph_expand.py)
│  │  ├─ agents/         (state.py, graph.py, nodes/{router,retriever,tracer,explainer,verifier,examiner,grader}.py, prompts/)
│  │  ├─ llm/            (client.py, budget.py)
│  │  ├─ security/       (redact.py, injection.py, ratelimit.py, limits.py)
│  │  ├─ export/         (markdown.py, anki.py)
│  │  └─ workers/        (arq_worker.py, tasks.py)
│  └─ tests/             (unit/, integration/, fixtures/repos/, eval/)
├─ frontend/
│  ├─ package.json  Dockerfile  next.config.ts  tailwind.config.ts
│  └─ src/
│     ├─ app/ (layout, page, repo/[id]/page, viva/[sessionId]/page, api/auth/[...nextauth])
│     ├─ components/ (panes/{ContextPane,ChatPane,CodePane}, CitationChip, TracePath, FileTree, ExaminerCard)
│     ├─ lib/ (api.ts, sse.ts, schemas.ts)
│     └─ hooks/
└─ scripts/ (seed_demo.py, eval.py)
```

## Data model (Postgres)
- `users(id, github_id, login, created_at)`
- `repos(id, owner, name, visibility, default_branch, created_by)`
- `snapshots(id, repo_id, commit_sha, status[queued|parsing|indexing|ready|failed], stats_json, summary_md)`
- `files(id, snapshot_id, path, language, sha, loc)`
- `symbols(id, file_id, name, qualified_name, kind[function|class|method|module], start_line, end_line, signature, docstring)`
- `edges(id, snapshot_id, caller_symbol_id, callee_symbol_id NULL, callee_name, kind[call|import|inherit], line)`
- `chunks(id, symbol_id, snapshot_id, text, tokens, embedding vector(1536), tsv tsvector)`  — HNSW index on embedding, GIN on tsv
- `conversations(id, user_id, snapshot_id)`, `messages(id, conversation_id, role, content, citations_json, created_at)`
- `viva_sessions(id, user_id, snapshot_id, difficulty, status)`, `viva_questions(id, session_id, text, topic, expected_points_json, user_answer, score, feedback_md)`
- `usage_ledger(id, user_id, day, input_tokens, output_tokens, cost_usd)`

## Key design decisions
1. **Index at symbol level**, not fixed-size windows: chunk = function/class/method + its signature + docstring + file path header. Oversize symbols split on inner blocks.
2. **Hybrid retrieval**: vector + FTS, fused via Reciprocal Rank Fusion, then **graph expansion** (add callers/callees of top hits, depth 1) to supply execution context.
3. **Snapshot by commit SHA**: everything is immutable per snapshot; re-index only on new SHA; cache answers per (snapshot, question hash).
4. **Call graph is best-effort** (static, name-based resolution with import tracking). Unresolved calls are kept with `callee_symbol_id = NULL` and flagged in traces — never silently dropped.
5. **Streaming**: SSE events `token`, `citation`, `trace_step`, `done`, `error`.
6. **LLM provider via LiteLLM** so users can bring their own key (BYOK) or use the demo budget.

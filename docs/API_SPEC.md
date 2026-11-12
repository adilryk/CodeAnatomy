# API SPEC (v1) — all under `/api/v1`, JSON, OpenAPI auto-generated

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | liveness/readiness |
| POST | `/repos` | body `{url, ref?}` → creates repo + snapshot, enqueues index job → `202 {snapshot_id}` |
| GET | `/repos/{id}` | repo metadata + snapshots |
| GET | `/snapshots/{id}` | status, stats, progress % |
| GET | `/snapshots/{id}/tree` | file tree with language + LOC |
| GET | `/snapshots/{id}/files?path=` | file content (redacted) for the code pane |
| GET | `/snapshots/{id}/symbols?q=` | symbol search |
| GET | `/snapshots/{id}/summary` | repo overview markdown |
| POST | `/snapshots/{id}/chat` | body `{conversation_id?, message, level}` → **SSE** stream |
| GET | `/conversations/{id}` | message history |
| POST | `/snapshots/{id}/trace` | body `{entry_symbol, depth}` → trace JSON (deterministic, no LLM) |
| POST | `/snapshots/{id}/viva` | create session `{difficulty, num_questions, focus?}` |
| POST | `/viva/{session_id}/answer` | `{question_id, answer}` → score + feedback |
| GET | `/viva/{session_id}` | session state and weak-spot report |
| GET | `/snapshots/{id}/export.md` | study guide Markdown |
| GET | `/viva/{session_id}/export.md` | viva report Markdown |
| GET | `/viva/{session_id}/export.csv` | Anki-compatible CSV |
| GET | `/usage` | today's token usage vs budget |

## SSE events (chat)
`event: token` `{text}` · `event: citation` `{path,start,end}` · `event: trace_step` `{...}` · `event: done` `{message_id, usage}` · `event: error` `{code,message}`

## Errors
RFC 7807 problem+json. Codes: `repo_too_large`, `rate_limited`, `budget_exceeded`, `unsupported_language`, `index_in_progress`, `not_found`.

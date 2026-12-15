# API SPEC (v1) — all under `/api/v1`, JSON, OpenAPI at `/api/v1/docs`

## Identity headers (set by the web proxy, see ADR 0003)
`Authorization: Bearer <HS256 JWT>` (signed-in, `sub` = GitHub user id) **or** `X-Client-Id: <anonymous id>`; falls back to a hashed client IP.
BYOK: `X-LLM-Api-Key` (+ optional `X-LLM-Model`) — used for that request only, never stored or logged, bypasses the shared budget.

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | liveness |
| GET | `/health/ready` | readiness (db + redis) |
| GET | `/demo` | demo repo `{url, ref}` |
| POST | `/repos` | body `{url, ref?}` → creates repo + snapshot, enqueues index job → `202 {snapshot_id, repo_id, status}` (idempotent per commit SHA) |
| GET | `/repos/{id}` | repo metadata + snapshots |
| GET | `/snapshots/{id}` | status, stage, progress %, stats, error |
| GET | `/snapshots/{id}/tree` | file list with language + LOC |
| GET | `/snapshots/{id}/files?path=` | file content (redacted) for the code pane |
| GET | `/snapshots/{id}/symbols?q=&path=&limit=` | symbol search (with caller/callee counts) |
| GET | `/snapshots/{id}/summary` | repo overview markdown + suggested questions |
| POST | `/snapshots/{id}/chat` | body `{conversation_id?, message, level}` → **SSE** stream |
| GET | `/conversations/{id}` | message history |
| POST | `/messages/{id}/feedback` | `{value: 1 \| -1}` → 204 |
| POST | `/snapshots/{id}/trace` | body `{entry_symbol, depth}` → trace JSON (deterministic, no LLM) |
| POST | `/snapshots/{id}/viva` | create session `{difficulty, num_questions: 5\|10\|15, focus?}` → 201 |
| POST | `/viva/{session_id}/answer` | `{question_id, answer, skip?}` → score + feedback (rubric/model answer revealed only now) |
| GET | `/viva/{session_id}` | session state and weak-spot report |
| GET | `/snapshots/{id}/export.md` | study guide Markdown |
| GET | `/viva/{session_id}/export.md` | viva report Markdown |
| GET | `/viva/{session_id}/export.csv` | Anki-compatible CSV (UTF-8 BOM) |
| GET | `/usage` | today's token usage vs budget, offline mode, kill switch |
| DELETE | `/me/data` | delete the caller's chats, viva sessions, usage and snapshots they created |

## SSE events (chat)
`event: meta` `{conversation_id}` · `event: token` `{text}` · `event: citation` `{path,start,end}` · `event: trace_step` `{step, depth, symbol, qualified_name, file, start, end, calls[], unresolved[]}` · `event: retry` `{attempt, reason}` (verifier rejected the draft — client clears it) · `event: done` `{message_id, conversation_id, content, citations[], low_confidence, bad_citations[], intent, cached, usage}` · `event: error` `{code,message}`. Heartbeat comment every 15 s.

## Errors
RFC 7807 `application/problem+json` with `code`: `repo_too_large`, `rate_limited` (+`Retry-After`), `budget_exceeded`, `unsupported_language`, `index_in_progress`, `not_found`, `invalid_request`, `service_disabled`, `upstream_error`, `internal_error`.

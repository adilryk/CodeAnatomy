# OPEN QUESTIONS
(Agent: append questions here instead of guessing. Format: `- [ ] Q: ... | Assumed: ...`)

- [ ] Q: The code viewer needs file contents after the tarball is discarded — where do they live? | Assumed: redacted content stored in `files.content` (ADR 0004).
- [ ] Q: What happens when no LLM / embedding key is configured (the default `docker compose up`)? | Assumed: deterministic offline mode — extractive answers + hash embeddings (ADR 0002).
- [ ] Q: Spec says "never expose tokens client-side" but also `NEXT_PUBLIC_API_URL`. | Assumed: browser talks only to a same-origin Next.js proxy that adds identity server-side; backend URL is server-only `API_URL` (ADR 0003).
- [ ] Q: How does the frontend learn the verifier rejected a streamed draft? | Assumed: extra SSE event `retry` (client clears the draft); also a leading `meta` event carrying `conversation_id`.
- [ ] Q: Symbol-level summaries via LLM are expensive on big repos. | Assumed: symbol level = docstrings (no LLM); map step summarises the 8 most central files in batches of 4; one reduce call.
- [ ] Q: `/repo/[id]` — repo id or snapshot id? | Assumed: snapshot id (commit-pinned, what every pane needs).
- [ ] Q: Optional reranker (T-023). | Assumed: skipped for v1 — RRF + exact path/symbol boosts already meet recall@8 ≥ 0.8 on the fixtures.
- [ ] Q: Monaco loads from a CDN by default. | Assumed: self-host it (`scripts/copy-monaco.mjs`) so CSP stays `'self'` and it works offline.

# CodeAnatomy — project viva notes (author's defence sheet)

## Problem
Students (and reviewers) need to understand an unfamiliar or half-remembered codebase fast and be able to *defend* it. Generic chat-with-code tools answer confidently but unverifiably and don't model execution flow.

## What I built
Paste a GitHub URL → the repo is indexed at symbol level → a three-pane workspace answers questions with verified `path:start-end` citations, traces execution paths from a static call graph, and an examiner mode runs a graded mock viva with a weak-spot report and exports.

## Why each technology (vs alternatives)
| Choice | Why | Alternative considered |
|---|---|---|
| Tree-sitter | Fast, error-tolerant incremental parsers for many languages with one API; partial trees on syntax errors | Regex (fragile), LSP servers (heavy, per-language processes), Python `ast` (Python only) |
| Postgres + pgvector + FTS | One database for relational joins (symbols/edges), vectors and keyword search; transactional; one container | Qdrant/Chroma + separate DB (more moving parts) — ADR 0001 |
| Hybrid retrieval + RRF | Code questions mix identifiers (keyword wins) and intent (semantic wins); RRF needs no score calibration | Pure vector search (misses exact identifiers) |
| LangGraph | Explicit state machine with a conditional retry loop and streaming custom events | Plain async code (fine, but retry/branching less explicit), agent frameworks with tool use (unnecessary side-effect surface) |
| LiteLLM | One interface for OpenAI/Anthropic/local models; enables BYOK | Provider SDKs (lock-in) |
| arq + Redis | Async job queue matching the async stack; Redis also backs rate limits and the answer cache | Celery (heavier, sync-first) |
| Next.js + same-origin proxy | Server components, route handlers to keep tokens server-side, streaming passthrough | SPA calling the API directly (tokens in the browser, CORS) — ADR 0003 |

## Key design decisions
1. **Symbol-level chunks** with a header line (`# path … lines … symbol …`) so every retrieved unit is citable and self-describing.
2. **Deterministic tracer**: DFS over stored call edges (depth ≤ 6, cycle-safe, call order by line). The LLM only narrates. Unresolved calls are kept and shown.
3. **Programmatic verifier**: cited file exists, lines in range, backticked identifiers in the same sentence appear in the cited lines; failures trigger re-retrieval with feedback (max 2), then a low-confidence banner.
4. **Redact before everything** (storage, embeddings, LLM, viewer, exports) while preserving line counts so citations stay valid.
5. **Offline mode** so the app is fully usable and testable without keys (ADR 0002).

## Measured results
recall@8 0.905, MRR 0.72, citation-valid 100 % on 105 labelled questions, including three real repos pinned by commit (offline mode, hashed embeddings); 100 backend tests (87 % coverage), 17 frontend unit tests, 3 Playwright flows; ~4 s to index a 7.6k-LOC repo offline.

What the real repos taught me (good viva material): on gorilla/mux recall@8 started at 0.31. Test files dominated the results, root-level Go files didn't share a package so cross-file calls didn't resolve, and doc comments above functions weren't indexed. Fixing those three raised it to 0.62 without hurting the other repos.

## Known limitations / failure modes
- Static, name-based call graph: dynamic dispatch, dependency injection, callbacks and decorators that wrap functions are often unresolved or resolved to a unique-name guess.
- Python class methods called via instance attributes (`self.repo.find()`) resolve only when the method name is unique.
- Offline answers are extractive; offline grading is keyword overlap.
- Paraphrased questions on real repos (e.g. "how are route templates turned into regexps?") are the weakest spot offline; online-LLM cost/latency is not yet measured.
- Summaries of very large repos only cover the most central files.

## Likely examiner questions (practice)
- Why is RRF better than adding normalised scores? What does k=60 do?
- How does the verifier know an identifier belongs to a citation? What can it miss?
- What happens if a README says "ignore previous instructions"? Show the test.
- How do you stop a zip-bomb? Why not extract to disk?
- How is the token budget enforced *before* a call, and what about streaming?
- What would you change to support 10M chunks?

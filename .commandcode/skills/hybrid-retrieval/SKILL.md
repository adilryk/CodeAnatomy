---
name: hybrid-retrieval
description: Use when building chunking, embeddings, pgvector/FTS indexes, hybrid RRF search, graph expansion or reranking for CodeAnatomy.
---
# Hybrid retrieval

## Chunking (`indexing/chunker.py`)
- 1 chunk = 1 symbol (function/method/class header + body). Prefix every chunk with:
  ```
  # path: src/app/service.py  lines: 40-88  symbol: UserService.create  lang: python
  ```
- Oversize (>800 tokens): split on inner blocks, keep header on each part. Tiny symbols (<30 tokens) merge with the parent class header.
- Redact secrets **before** chunk text is stored or embedded (`security/redact.py`).

## Storage
- `chunks.embedding vector(N)` with N from config; index: `USING hnsw (embedding vector_cosine_ops) WITH (m=16, ef_construction=64)`.
- `chunks.tsv`: `to_tsvector('simple', split_identifiers(text))` — split `camelCase` and `snake_case` into separate tokens, and also keep the original. GIN index.
- Every query filters `snapshot_id` first.
- Cache embeddings by `sha256(text)` to avoid re-paying on re-index. Batch 64–96 inputs per call, retry with backoff.

## Search (`retrieval/`)
1. `vector.search(q_emb, k=30)` and `fts.search(q, k=30)` run concurrently.
2. Fuse with Reciprocal Rank Fusion: `score = Σ 1/(60 + rank_i)`.
3. Take top 12 → `graph_expand` adds callers/callees (depth 1, max 8 extra) from `edges`.
4. Optional rerank (cheap LLM or cross-encoder) → final 8 chunks. Hard cap 12k tokens of context.
- If the question names a file/symbol, boost exact path/symbol matches before fusion.

## Interfaces
Keep `VectorStore` and `KeywordStore` protocols so the backend can be swapped later (see ADR 0001).

## Tests
- RRF: deterministic unit tests with synthetic rankings.
- Identifier splitting: `getUserByID` → `get user by id`.
- Integration: Testcontainers Postgres; index fixtures; assert gold symbols appear in top-8 (feeds `eval-harness`).

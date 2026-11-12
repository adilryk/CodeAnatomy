# ADR 0001: pgvector over a dedicated vector DB
Status: accepted
Context: Need vector + keyword search + relational joins (symbols, edges) with one-command setup.
Decision: Postgres 16 + pgvector (HNSW) + FTS. Retrieval code sits behind `retrieval/` interfaces so Qdrant/Chroma can be swapped in.
Consequences: Fewer containers, transactional consistency, simpler CI; may need migration if scale exceeds ~10M chunks.

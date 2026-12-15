"""Embeddings via LiteLLM (batched, retried) with a deterministic offline fallback.

``EMBEDDING_MODEL=hash`` (or no provider key) uses ``HashEmbedder``: feature-hashed
bag of identifiers. It needs no network and keeps the whole pipeline runnable offline;
retrieval quality then leans on FTS + RRF.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
from typing import Protocol

from app.core.logging import get_logger
from app.indexing.chunker import search_text

log = get_logger(__name__)
BATCH = 64


class Embedder(Protocol):
    model: str
    dim: int

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashEmbedder:
    """Deterministic, offline. Signed feature hashing over identifier tokens, L2-normalised."""

    def __init__(self, dim: int) -> None:
        self.dim = dim
        self.model = f"hash-{dim}"

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for tok in search_text(text).split():
            h = int.from_bytes(hashlib.blake2b(tok.encode(), digest_size=8).digest(), "big")
            v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]


class LiteLLMEmbedder:
    def __init__(self, model: str, dim: int, api_key: str | None = None, retries: int = 3) -> None:
        self.model = model
        self.dim = dim
        self._api_key = api_key
        self._retries = retries

    async def embed(self, texts: list[str]) -> list[list[float]]:
        import litellm

        out: list[list[float]] = []
        for i in range(0, len(texts), BATCH):
            batch = [t[:24_000] for t in texts[i : i + BATCH]]
            for attempt in range(self._retries + 1):
                try:
                    kwargs: dict[str, object] = {"model": self.model, "input": batch}
                    if self._api_key:
                        kwargs["api_key"] = self._api_key
                    if self.model.startswith("text-embedding-3"):
                        kwargs["dimensions"] = self.dim
                    resp = await litellm.aembedding(**kwargs)
                    out.extend([list(map(float, d["embedding"])) for d in resp.data])
                    cost = getattr(resp, "_hidden_params", {}).get("response_cost")
                    log.info("embedded_batch", model=self.model, n=len(batch), cost_usd=cost)
                    break
                except Exception as exc:
                    if attempt == self._retries:
                        raise
                    log.warning("embedding_retry", attempt=attempt, error_type=type(exc).__name__)
                    await asyncio.sleep(2**attempt)
        return out


def make_embedder(model: str, dim: int) -> Embedder:
    if model in ("hash", "fake", ""):
        return HashEmbedder(dim)
    return LiteLLMEmbedder(model, dim)

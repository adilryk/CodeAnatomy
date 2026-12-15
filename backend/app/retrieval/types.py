from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RetrievedChunk:
    id: int
    path: str
    start_line: int
    end_line: int
    symbol_name: str
    symbol_id: int | None
    text: str  # header + code (redacted)
    tokens: int
    score: float = 0.0
    source: str = "hybrid"  # hybrid | boost | graph

    @property
    def body(self) -> str:
        """Chunk text without the ``# path: ...`` header line."""
        return self.text.split("\n", 1)[1] if "\n" in self.text else ""

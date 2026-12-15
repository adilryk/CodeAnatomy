"""Ingestion limits (docs/SECURITY.md §Ingestion limits)."""

from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings


@dataclass(frozen=True)
class IngestLimits:
    max_download_bytes: int = 100 * 1024 * 1024
    max_files: int = 5_000
    max_file_bytes: int = 1_000_000
    max_extracted_bytes: int = 500 * 1024 * 1024
    max_ratio: int = 100
    timeout_s: int = 600

    @classmethod
    def from_settings(cls, s: Settings) -> IngestLimits:
        return cls(
            max_download_bytes=s.max_repo_mb * 1024 * 1024,
            max_files=s.max_files,
            max_file_bytes=s.max_file_bytes,
            max_extracted_bytes=s.max_extracted_mb * 1024 * 1024,
            max_ratio=s.max_compression_ratio,
            timeout_s=s.index_timeout_s,
        )

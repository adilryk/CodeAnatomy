"""Tree-sitter parsing + call graph."""

from __future__ import annotations

from app.core.logging import get_logger
from app.ingestion.extract import SourceFile
from app.ingestion.filters import is_code_language
from app.parsing.languages import extractor_for
from app.parsing.symbols import ParsedFile

log = get_logger(__name__)


def parse_source_files(files: list[SourceFile]) -> list[ParsedFile]:
    """Parse every code file; never raises on bad syntax (partial trees are kept)."""
    parsed: list[ParsedFile] = []
    for f in files:
        if not is_code_language(f.language):
            continue
        extractor = extractor_for(f.language or "")
        if extractor is None:
            continue
        try:
            parsed.append(extractor.extract(f.text.encode("utf-8"), f.path))
        except Exception as exc:  # defensive: one bad file must not fail the job
            log.warning("parse_failed", path=f.path, error_type=type(exc).__name__)
    return parsed

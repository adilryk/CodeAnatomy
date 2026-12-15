"""Safe tarball extraction (path traversal, links, devices, zip-bomb, size caps).

We never write repo files to disk: members are streamed and kept in memory as
``SourceFile`` objects (bounded by the limits), so there is nothing to clean up and
no way for a crafted archive to escape a directory.
"""

from __future__ import annotations

import tarfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import IO

from app.ingestion.filters import is_binary, is_ignored_path, language_for, looks_generated
from app.security.limits import IngestLimits


class UnsafeArchiveError(Exception):
    """Archive is malicious or breaks a hard limit."""


@dataclass
class SourceFile:
    path: str
    text: str
    language: str | None


@dataclass
class ExtractReport:
    files: list[SourceFile] = field(default_factory=list)
    skipped_links: int = 0
    skipped_large: int = 0
    skipped_binary: int = 0
    skipped_ignored: int = 0
    truncated: bool = False
    extracted_bytes: int = 0


def _safe_relpath(name: str) -> str:
    if name.startswith(("/", "\\")) or (len(name) > 1 and name[1] == ":"):
        raise UnsafeArchiveError("absolute path in archive")
    parts = PurePosixPath(name.replace("\\", "/")).parts
    if any(p == ".." for p in parts):
        raise UnsafeArchiveError("path traversal in archive")
    # GitHub tarballs wrap everything in "<owner>-<repo>-<sha>/"
    return "/".join(parts[1:]) if len(parts) > 1 else ""


def iter_members(tar: tarfile.TarFile) -> Iterator[tarfile.TarInfo]:
    while True:
        member = tar.next()
        if member is None:
            return
        yield member


def safe_extract(fileobj: IO[bytes], compressed_size: int, limits: IngestLimits) -> ExtractReport:
    report = ExtractReport()
    budget = min(limits.max_extracted_bytes, max(compressed_size, 1) * limits.max_ratio)
    try:
        tar = tarfile.open(fileobj=fileobj, mode="r|*")  # noqa: SIM115 – closed by `with tar` below
    except tarfile.TarError as exc:
        raise UnsafeArchiveError("not a valid tar archive") from exc
    with tar:
        for member in iter_members(tar):
            rel = _safe_relpath(member.name)
            if member.issym() or member.islnk():
                report.skipped_links += 1
                continue
            if member.isdev() or member.isfifo() or member.ischr() or member.isblk():
                raise UnsafeArchiveError("device file in archive")
            if not member.isfile() or not rel:
                continue
            report.extracted_bytes += member.size
            if report.extracted_bytes > budget:
                raise UnsafeArchiveError("archive expands beyond the allowed size (zip-bomb guard)")
            if is_ignored_path(rel):
                report.skipped_ignored += 1
                continue
            if member.size > limits.max_file_bytes:
                report.skipped_large += 1
                continue
            if len(report.files) >= limits.max_files:
                report.truncated = True
                continue
            handle = tar.extractfile(member)
            if handle is None:
                continue
            data = handle.read(limits.max_file_bytes + 1)
            if is_binary(data):
                report.skipped_binary += 1
                continue
            text = data.decode("utf-8", errors="replace").replace("\r\n", "\n")
            if looks_generated(text):
                report.skipped_ignored += 1
                continue
            report.files.append(SourceFile(rel, text, language_for(rel)))
    return report


def load_directory(root: str, limits: IngestLimits) -> ExtractReport:
    """Read a local directory with the same filters/limits (fixtures, seed script, tests).

    Symlinks are skipped, exactly like in archives.
    """
    from pathlib import Path

    report = ExtractReport()
    base = Path(root).resolve()
    for p in sorted(base.rglob("*")):
        if p.is_symlink():
            report.skipped_links += 1
            continue
        if not p.is_file():
            continue
        rel = p.relative_to(base).as_posix()
        if is_ignored_path(rel):
            report.skipped_ignored += 1
            continue
        size = p.stat().st_size
        if size > limits.max_file_bytes:
            report.skipped_large += 1
            continue
        if len(report.files) >= limits.max_files:
            report.truncated = True
            continue
        data = p.read_bytes()
        report.extracted_bytes += size
        if is_binary(data):
            report.skipped_binary += 1
            continue
        text = data.decode("utf-8", errors="replace").replace("\r\n", "\n")
        if looks_generated(text):
            report.skipped_ignored += 1
            continue
        report.files.append(SourceFile(rel, text, language_for(rel)))
    return report

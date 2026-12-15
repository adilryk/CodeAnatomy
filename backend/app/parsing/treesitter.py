"""Tree-sitter wrapper: one parser per language (reused), shared node helpers."""

from __future__ import annotations

from collections.abc import Iterator
from functools import cache
from pathlib import PurePosixPath

from tree_sitter import Node, Parser, Tree
from tree_sitter_language_pack import get_parser

# our language id -> tree-sitter-language-pack grammar name
GRAMMARS: dict[str, str] = {
    "python": "python",
    "javascript": "javascript",
    "typescript": "typescript",
    "tsx": "tsx",
    "java": "java",
    "go": "go",
    "c": "c",
    "cpp": "cpp",
}


@cache
def parser_for(language: str) -> Parser:
    return get_parser(GRAMMARS[language])


def parse(language: str, source: bytes) -> Tree:
    return parser_for(language).parse(source)


def prefetch(languages: list[str] | None = None) -> None:
    """Download grammars ahead of time (used by the Docker build)."""
    for lang in languages or list(GRAMMARS):
        parser_for(lang)


def text(node: Node | None) -> str:
    if node is None or node.text is None:
        return ""
    return node.text.decode("utf-8", errors="replace")


def line_range(node: Node) -> tuple[int, int]:
    start = node.start_point[0] + 1
    end = node.end_point[0] + 1
    # a node ending at column 0 really ended on the previous line
    if node.end_point[1] == 0 and end > start:
        end -= 1
    return start, end


def count_errors(node: Node) -> int:
    if not node.has_error:
        return 0
    n = 0
    stack = [node]
    while stack:
        cur = stack.pop()
        if cur.type == "ERROR" or cur.is_missing:
            n += 1
        stack.extend(c for c in cur.children if c.has_error or c.is_missing)
    return n


def walk(node: Node) -> Iterator[Node]:
    stack = [node]
    while stack:
        cur = stack.pop()
        yield cur
        stack.extend(reversed(cur.children))


def module_name(path: str, strip_ext: bool = True) -> str:
    p = PurePosixPath(path)
    parts = list(p.parts)
    if strip_ext and parts:
        stem = PurePosixPath(parts[-1]).stem
        parts[-1] = stem
    if parts and parts[-1] in ("__init__", "index") and len(parts) > 1:
        parts = parts[:-1]
    return ".".join(parts)


def first_line(s: str, limit: int = 300) -> str:
    s = " ".join(s.split())
    return s[:limit]

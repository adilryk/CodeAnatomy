"""Parser contract (see .commandcode/skills/tree-sitter-parsing)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

SymbolKind = Literal["module", "class", "function", "method"]


@dataclass
class Symbol:
    name: str
    qualified_name: str
    kind: SymbolKind
    start_line: int  # 1-based inclusive
    end_line: int  # 1-based inclusive
    signature: str = ""
    docstring: str | None = None
    parent: str | None = None  # qualified name of the enclosing symbol
    bases: list[str] = field(default_factory=list)  # raw base-class names (classes only)


@dataclass
class Import:
    module: str  # raw module spec ("app.auth", "./util", "fmt")
    names: list[str]  # imported names ([] = whole module)
    alias: str | None  # local alias for whole-module imports
    line: int
    aliases: dict[str, str] = field(default_factory=dict)  # local name -> imported name
    level: int = 0  # python relative import level


@dataclass
class CallSite:
    caller_qualified_name: str
    callee_name: str  # last identifier, e.g. "save"
    receiver: str | None  # e.g. "self", "self.repo", "utils"
    line: int

    @property
    def raw(self) -> str:
        """Display form of the call, e.g. ``self.repo.save``; long receivers are elided."""
        if not self.receiver:
            return self.callee_name
        receiver = " ".join(self.receiver.split())
        if len(receiver) > 40:
            receiver = "…" + receiver[-20:]
        return f"{receiver}.{self.callee_name}"


@dataclass
class ParsedFile:
    path: str
    language: str
    module: str
    symbols: list[Symbol] = field(default_factory=list)
    imports: list[Import] = field(default_factory=list)
    calls: list[CallSite] = field(default_factory=list)
    parse_errors: int = 0
    loc: int = 0


class LanguageExtractor(Protocol):
    language: str

    def extract(self, source: bytes, path: str) -> ParsedFile: ...

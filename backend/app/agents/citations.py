"""Citation format ``[path:start-end]`` – the single source of truth for the regex – and the
programmatic verifier (no LLM): cited files must exist in the snapshot, line ranges must be
inside the file, and identifiers an answer attributes to a citation must appear in those lines.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CITATION_RE = re.compile(r"\[([A-Za-z0-9_.@+\-/]+):(\d+)(?:-(\d+))?\]")
_BACKTICK = re.compile(r"`([^`\n]{1,80})`")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z`*\[])|\n+")


@dataclass(frozen=True)
class Citation:
    path: str
    start: int
    end: int

    def as_text(self) -> str:
        return f"[{self.path}:{self.start}-{self.end}]"

    def to_dict(self) -> dict[str, object]:
        return {"path": self.path, "start": self.start, "end": self.end}


def parse_citations(text: str) -> list[Citation]:
    out: list[Citation] = []
    for m in CITATION_RE.finditer(text):
        start = int(m.group(2))
        end = int(m.group(3) or start)
        c = Citation(m.group(1), start, end)
        if c not in out:
            out.append(c)
    return out


@dataclass
class VerifyResult:
    ok: bool
    text: str  # answer with normalised citation paths
    citations: list[Citation] = field(default_factory=list)
    bad: list[Citation] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _normalise_paths(text: str, paths: set[str]) -> str:
    """Rewrite ``[auth.py:3-9]`` → ``[app/auth.py:3-9]`` when the suffix is unambiguous."""

    def fix(m: re.Match[str]) -> str:
        path = m.group(1).lstrip("./")
        if path in paths:
            return m.group(0).replace(m.group(1), path, 1)
        matches = [p for p in paths if p.endswith("/" + path)]
        if len(matches) == 1:
            return m.group(0).replace(m.group(1), matches[0], 1)
        return m.group(0)

    return CITATION_RE.sub(fix, text)


def _identifier_tokens(code_span: str) -> list[str]:
    """`AuthService.login()` → ["login"]; ignores literals/keywords and short tokens."""
    span = code_span.strip()
    if not span or span[0] in "\"'0123456789" or " " in span.strip("() "):
        return []
    last = re.split(r"\.|::|->|/", span.rstrip("()"))[-1]
    toks = _IDENT.findall(last)
    return [t for t in toks[:1] if len(t) >= 3]


def verify_answer(
    answer: str, files: dict[str, list[str]], all_paths: set[str], require_citation: bool = True
) -> VerifyResult:
    text = _normalise_paths(answer, all_paths)
    cites = parse_citations(text)
    res = VerifyResult(ok=True, text=text, citations=cites)
    for c in cites:
        lines = files.get(c.path)
        if lines is None:
            res.bad.append(c)
            res.problems.append(
                f"{c.as_text()} cites a file that does not exist in this repository"
            )
        elif not (1 <= c.start <= c.end <= len(lines)):
            res.bad.append(c)
            res.problems.append(f"{c.as_text()} is outside the file ({len(lines)} lines)")
    if require_citation and not cites:
        res.problems.append("the answer has no [path:start-end] citations")
    # identifiers attributed to citations must appear in the cited lines
    for sentence in _SENTENCE_SPLIT.split(text):
        sc = [c for c in parse_citations(sentence) if c not in res.bad and c.path in files]
        if not sc:
            continue
        cited = "\n".join("\n".join(files[c.path][c.start - 1 : c.end]) for c in sc)
        for span in _BACKTICK.findall(CITATION_RE.sub("", sentence)):
            for ident in _identifier_tokens(span):
                if ident not in cited:
                    res.problems.append(
                        f"`{ident}` does not appear in {', '.join(c.as_text() for c in sc)}"
                    )
                    for c in sc:
                        if c not in res.bad:
                            res.bad.append(c)
    res.ok = not res.problems
    return res

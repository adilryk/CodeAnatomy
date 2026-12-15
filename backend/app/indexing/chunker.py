"""Symbol-level chunker.

* 1 chunk = 1 symbol (function / method / class), prefixed with a header line:
  ``# path: src/x.py  lines: 40-88  symbol: Service.create  lang: python``
* oversize symbols (> MAX_TOKENS) are split on blank-line (inner block) boundaries,
  every part keeps the header and its own exact line range
* tiny methods (< MIN_TOKENS) fold into their (non-oversize) class chunk
* top-level code outside any symbol and non-code text files become line-window chunks
Input text is already redacted (line count preserved), so ranges stay citable.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass

from app.parsing.symbols import ParsedFile, Symbol

MAX_TOKENS = 800
MIN_TOKENS = 30
WINDOW_LINES = 60

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


IMPORT_LINE = re.compile(
    r"^\s*(?:from\s+\S+\s+import\b|import\s|#\s*include\b|package\s|using\s|"
    r"(?:const|let|var)\s+.*=\s*require\(|export\s+(?:\*|\{[^}]*\})\s+from\b|\)|\w+\s*,?\s*$)"
)


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def split_identifier(word: str) -> list[str]:
    """``getUserByID`` → ``[get, user, by, id]``; ``snake_case`` → ``[snake, case]``."""
    parts: list[str] = []
    for piece in word.split("_"):
        parts.extend(m.group(0).lower() for m in _CAMEL.finditer(piece))
    return [p for p in parts if p]


def light_stem(word: str) -> str:
    """Tiny suffix stripper so 'dispatches'/'dispatching' meet 'dispatch' in FTS.

    Postgres' 'simple' config keeps identifiers intact but doesn't stem; this adds the
    stemmed form next to the original instead of replacing it.
    """
    w = word.lower()
    if len(w) <= 4 or not w.isalpha():
        return w
    for suffix, repl in (
        ("ies", "y"),
        ("sses", "ss"),
        ("ches", "ch"),
        ("shes", "sh"),
        ("xes", "x"),
        ("ing", ""),
        ("ed", ""),
        ("es", "e"),
        ("s", ""),
    ):
        if w.endswith(suffix) and not w.endswith("ss") and len(w) - len(suffix) >= 3:
            return w[: len(w) - len(suffix)] + repl
    return w


def search_text(text: str) -> str:
    """Original identifiers, their split parts and light stems, for Postgres 'simple' FTS."""
    out: list[str] = []
    for m in _IDENT.finditer(text):
        word = m.group(0)
        lw = word.lower()
        out.append(lw)
        pieces = split_identifier(word)
        if len(pieces) > 1:
            out.extend(pieces)
        for p in pieces or [lw]:
            stem = light_stem(p)
            if stem != p:
                out.append(stem)
    return " ".join(out)


@dataclass
class ChunkDraft:
    path: str
    start_line: int
    end_line: int
    symbol_qualified_name: str | None
    symbol_name: str
    language: str | None
    text: str
    tokens: int
    search_text: str
    doc: str = ""  # leading doc comment that lies outside the cited lines (Go/Java/C/JS)
    embed_override: str | None = None  # e.g. module code without its import block

    @property
    def embed_text(self) -> str:
        """What gets embedded: the chunk plus its doc comment when that isn't already inside."""
        if self.embed_override is not None:
            return self.embed_override
        return f"{self.text}\n{self.doc}" if self.doc else self.text


def _header(path: str, start: int, end: int, symbol: str, lang: str | None) -> str:
    sym = f"  symbol: {symbol}" if symbol else ""
    return f"# path: {path}  lines: {start}-{end}{sym}  lang: {lang or 'text'}"


def _make(
    path: str,
    lines: list[str],
    start: int,
    end: int,
    qn: str | None,
    name: str,
    lang: str | None,
    docstring: str | None = None,
) -> ChunkDraft:
    body = "\n".join(lines[start - 1 : end])
    text = f"{_header(path, start, end, qn or name, lang)}\n{body}"
    doc = " ".join((docstring or "").split())
    if doc and doc[:40] in " ".join(body.split()):
        doc = ""  # already part of the chunk (e.g. Python docstrings)
    return ChunkDraft(
        path,
        start,
        end,
        qn,
        name,
        lang,
        text,
        estimate_tokens(text),
        search_text(f"{path} {qn or ''} {doc} {body}"),
        doc,
    )


def _split_range(lines: list[str], start: int, end: int) -> list[tuple[int, int]]:
    """Split [start, end] into parts under MAX_TOKENS, preferring blank-line boundaries."""
    parts: list[tuple[int, int]] = []
    cur_start = start
    cur_tokens = 0
    last_blank: int | None = None
    for ln in range(start, end + 1):
        cur_tokens += estimate_tokens(lines[ln - 1] + "\n")
        if not lines[ln - 1].strip():
            last_blank = ln
        if cur_tokens >= MAX_TOKENS and ln < end:
            cut = last_blank if last_blank and last_blank > cur_start + 5 else ln
            parts.append((cur_start, cut))
            cur_start = cut + 1
            cur_tokens = sum(estimate_tokens(lines[i - 1] + "\n") for i in range(cur_start, ln + 1))
            last_blank = None
    if cur_start <= end:
        parts.append((cur_start, end))
    return parts


def _tokens_of(lines: list[str], start: int, end: int) -> int:
    return estimate_tokens("\n".join(lines[start - 1 : end]))


def chunk_parsed_file(pf: ParsedFile, text: str) -> list[ChunkDraft]:
    lines = text.split("\n")
    n = len(lines)
    chunks: list[ChunkDraft] = []
    symbols = [s for s in pf.symbols if s.kind != "module"]
    by_qn: dict[str, Symbol] = {s.qualified_name: s for s in symbols}
    covered = [False] * (n + 2)

    def small_class(s: Symbol) -> bool:
        return s.kind == "class" and _tokens_of(lines, s.start_line, s.end_line) <= MAX_TOKENS

    for s in symbols:
        start, end = max(1, s.start_line), min(n, s.end_line)
        if start > end:
            continue
        for i in range(start, end + 1):
            covered[i] = True
        tokens = _tokens_of(lines, start, end)
        parent = by_qn.get(s.parent or "")
        if tokens < MIN_TOKENS and parent is not None and small_class(parent):
            continue  # folded into its class chunk
        if tokens <= MAX_TOKENS:
            chunks.append(
                _make(
                    pf.path, lines, start, end, s.qualified_name, s.name, pf.language, s.docstring
                )
            )
            continue
        if s.kind == "class":
            # big class: header up to its first member only (members have their own chunks)
            members = [m for m in symbols if m.parent == s.qualified_name]
            first = min((m.start_line for m in members), default=end + 1)
            head_end = max(start, min(end, first - 1))
            for a, b in _split_range(lines, start, head_end):
                chunks.append(
                    _make(pf.path, lines, a, b, s.qualified_name, s.name, pf.language, s.docstring)
                )
            continue
        for a, b in _split_range(lines, start, end):
            chunks.append(
                _make(pf.path, lines, a, b, s.qualified_name, s.name, pf.language, s.docstring)
            )

    # top-level code not inside any symbol (imports, module statements)
    chunks.extend(_uncovered_windows(pf.path, lines, covered, pf.module, pf.language))
    return chunks


def _uncovered_windows(
    path: str, lines: list[str], covered: list[bool], module: str, lang: str | None
) -> list[ChunkDraft]:
    out: list[ChunkDraft] = []
    n = len(lines)
    i = 1
    while i <= n:
        if covered[i] or not lines[i - 1].strip():
            i += 1
            continue
        start = i
        while i <= n and not covered[i] and i - start < WINDOW_LINES:
            i += 1
        end = i - 1
        while end > start and not lines[end - 1].strip():
            end -= 1
        if _tokens_of(lines, start, end) >= 8:
            chunk = _make(path, lines, start, end, module, module.rsplit(".", 1)[-1], lang)
            # import blocks repeat every class name in the package; keep them citable but
            # index only their non-import lines so they don't outrank the definitions
            body = [ln for ln in lines[start - 1 : end] if not IMPORT_LINE.match(ln)]
            chunk.search_text = search_text(f"{path} {module} {' '.join(body)}")
            chunk.embed_override = chunk.text.split("\n", 1)[0] + "\n" + "\n".join(body)
            out.append(chunk)
    return out


def chunk_text_file(path: str, text: str, language: str | None) -> list[ChunkDraft]:
    """Line windows for docs/config; markdown splits on headings."""
    lines = text.split("\n")
    n = len(lines)
    if n == 0 or not text.strip():
        return []
    bounds: list[int] = [1]
    if language == "markdown":
        bounds = [1] + [i + 1 for i, ln in enumerate(lines) if ln.startswith("#") and i > 0]
    out: list[ChunkDraft] = []
    bounds.append(n + 1)
    for a, b in itertools.pairwise(bounds):
        for start in range(a, b, WINDOW_LINES):
            end = min(b - 1, start + WINDOW_LINES - 1)
            while end > start and not lines[end - 1].strip():
                end -= 1
            if any(ln.strip() for ln in lines[start - 1 : end]):
                for x, y in _split_range(lines, start, end):
                    out.append(_make(path, lines, x, y, None, path.rsplit("/", 1)[-1], language))
    return out

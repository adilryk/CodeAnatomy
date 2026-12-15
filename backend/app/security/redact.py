"""Secret redaction for analysed-repo content (docs/SECURITY.md §Secrets).

Guarantees:
* replaces secrets with ``[REDACTED:<type>]``
* idempotent (redacting twice == redacting once)
* preserves the number of lines, so ``path:start-end`` citations stay valid
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

_KEYWORDS = r"(?:secret|token|passw(?:or)?d|pwd|api[_-]?key|access[_-]?key|private[_-]?key|auth|credential|client[_-]?secret)"

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,255}\b")),
    ("github_token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,255}\b")),
    ("slack_token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b")),
    ("stripe_key", re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("anthropic_key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}")),
    ("openai_key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{20,}")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")),
    ("url_credentials", re.compile(r"(?<=://)[^\s:/@'\"]+:[^\s:/@'\"]{3,}(?=@)")),
]

# key = "value" / key: 'value'
_QUOTED_ASSIGN = re.compile(
    rf"(?i)(\b[\w.\-]*{_KEYWORDS}[\w\-]*[\"']?\s*(?::=|=|:)\s*)([\"'])([^\"'\n]{{8,}})\2"
)
# .env style:  API_KEY=value   (start of line, unquoted)
_ENV_ASSIGN = re.compile(
    rf"(?im)^(\s*(?:export\s+)?[A-Z0-9_]*{_KEYWORDS}[A-Z0-9_]*\s*=\s*)([^\s#\"']{{8,}})\s*$"
)
# any long high-entropy quoted string on a line that mentions a keyword
_QUOTED = re.compile(r"([\"'])([A-Za-z0-9+/=_\-.]{20,})\1")
_KEYWORD_RE = re.compile(_KEYWORDS, re.IGNORECASE)

_PK_BEGIN = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----")
_PK_END = re.compile(r"-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----")

_PLACEHOLDER = re.compile(
    r"(?i)(?:\$\{|\{\{|<|%\(|your[_-]|example|changeme|placeholder|dummy|x{5,}|\*{3,}|redacted|"
    r"os\.environ|getenv|process\.env|settings\.|config\.|none|null|true|false)"
)
_MARK = "[REDACTED:{}]"


def shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    counts = Counter(value)
    n = len(value)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


def _looks_secret(value: str, min_entropy: float) -> bool:
    if _PLACEHOLDER.search(value) or value.startswith("[REDACTED"):
        return False
    if " " in value.strip():
        return False
    return shannon_entropy(value) >= min_entropy


@dataclass(frozen=True)
class RedactionResult:
    text: str
    count: int


def _redact_line(line: str) -> tuple[str, int]:
    count = 0
    for kind, pattern in _PATTERNS:
        line, n = pattern.subn(_MARK.format(kind), line)
        count += n

    def _quoted(m: re.Match[str]) -> str:
        nonlocal count
        if _looks_secret(m.group(3), 3.0):
            count += 1
            return f"{m.group(1)}{m.group(2)}{_MARK.format('secret')}{m.group(2)}"
        return m.group(0)

    line = _QUOTED_ASSIGN.sub(_quoted, line)

    def _env(m: re.Match[str]) -> str:
        nonlocal count
        if _looks_secret(m.group(2), 2.5):
            count += 1
            return f"{m.group(1)}{_MARK.format('secret')}"
        return m.group(0)

    line = _ENV_ASSIGN.sub(_env, line)

    if _KEYWORD_RE.search(line):

        def _entropy(m: re.Match[str]) -> str:
            nonlocal count
            if _looks_secret(m.group(2), 4.5):
                count += 1
                return f"{m.group(1)}{_MARK.format('high_entropy')}{m.group(1)}"
            return m.group(0)

        line = _QUOTED.sub(_entropy, line)
    return line, count


def redact(text: str) -> RedactionResult:
    """Redact secrets from ``text`` preserving line count."""
    if not text:
        return RedactionResult(text, 0)
    lines = text.split("\n")
    out: list[str] = []
    total = 0
    in_key = False
    for line in lines:
        if in_key:
            if _PK_END.search(line):
                in_key = False
                out.append(_PK_END.sub(_MARK.format("private_key"), line))
            else:
                out.append(_MARK.format("private_key") if line.strip() else line)
            continue
        begin = _PK_BEGIN.search(line)
        if begin:
            total += 1
            end = _PK_END.search(line, begin.end())
            if end:  # single-line key (e.g. "\n" escaped in a string)
                out.append(line[: begin.start()] + _MARK.format("private_key") + line[end.end() :])
            else:
                in_key = True
                out.append(line[: begin.start()] + _MARK.format("private_key"))
            continue
        new, n = _redact_line(line)
        total += n
        out.append(new)
    return RedactionResult("\n".join(out), total)


def redact_text(text: str) -> str:
    return redact(text).text

"""Index-time summarizer: symbol → file → repo overview (stored in snapshots.summary_md).

Map-reduce, kept cheap: symbol-level summaries come from docstrings (no LLM); the most
central files are summarised in batches (map) and folded into one overview (reduce).
In offline mode the same structure is produced extractively.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field

from app.llm.client import CallOptions, LLMClient
from app.security.injection import UNTRUSTED_NOTICE, wrap_text

ENTRY_NAMES = frozenset(
    {
        "main",
        "create_app",
        "app",
        "run",
        "start",
        "serve",
        "server",
        "cli",
        "handler",
        "index",
        "bootstrap",
        "setup",
    }
)


@dataclass
class SymbolInfo:
    id: int
    path: str
    name: str
    qualified_name: str
    kind: str
    start_line: int
    end_line: int
    signature: str
    docstring: str | None
    degree: int = 0
    callers: int = 0
    callees: int = 0


@dataclass
class RepoFacts:
    full_name: str
    commit_sha: str
    languages: dict[str, int]
    files: int
    readme: str | None
    symbols: list[SymbolInfo] = field(default_factory=list)
    file_docs: dict[str, str] = field(default_factory=dict)
    file_edges: set[tuple[str, str]] = field(default_factory=set)  # (from_path, to_path)

    def top_symbols(self, n: int = 12) -> list[SymbolInfo]:
        cands = [s for s in self.symbols if s.kind != "module"]
        return sorted(cands, key=lambda s: (-s.degree, s.path, s.start_line))[:n]

    def top_files(self, n: int = 8) -> list[str]:
        score: Counter[str] = Counter()
        for s in self.symbols:
            score[s.path] += s.degree + 1
        return [p for p, _ in score.most_common(n)]

    def entry_points(self, n: int = 5) -> list[SymbolInfo]:
        named = [
            s for s in self.symbols if s.kind in ("function", "method") and s.name in ENTRY_NAMES
        ]
        # methods sharing a name with other methods are usually polymorphic overrides
        # reached via dynamic dispatch, not entry points
        dup = Counter(s.name for s in self.symbols if s.kind == "method")
        roots = sorted(
            (
                s
                for s in self.symbols
                if s.kind in ("function", "method")
                and s.callers == 0
                and s.callees >= 2
                and dup[s.name] <= 1
                and not s.name.startswith("test")
            ),
            key=lambda s: -s.callees,
        )
        out: list[SymbolInfo] = []
        for s in [*named, *roots]:
            if s not in out:
                out.append(s)
        return out[:n]


def cite(s: SymbolInfo) -> str:
    return f"[{s.path}:{s.start_line}-{s.end_line}]"


def _first_paragraph(md: str | None, limit: int = 600) -> str:
    if not md:
        return ""
    paras = [p.strip() for p in re.split(r"\n\s*\n", md) if p.strip()]
    for p in paras:
        if p.startswith(("#", "!", "[!", "<", "```")):
            continue
        return " ".join(p.split())[:limit]
    return ""


def _doc_line(doc: str | None) -> str:
    return " ".join((doc or "").split()).split(". ")[0][:160]


def extractive_overview(f: RepoFacts) -> str:
    langs = ", ".join(
        f"{k} ({v:,} LOC)" for k, v in sorted(f.languages.items(), key=lambda kv: -kv[1])[:5]
    )
    lines = [f"# {f.full_name}", ""]
    intro = _first_paragraph(f.readme)
    if intro:
        lines += [intro, ""]
    lines += [
        "## At a glance",
        f"- **Commit:** `{f.commit_sha[:7]}`",
        f"- **Languages:** {langs or 'n/a'}",
        f"- **Files indexed:** {f.files:,} · **Symbols:** {sum(1 for s in f.symbols if s.kind != 'module'):,}",
        "",
    ]
    entries = f.entry_points()
    if entries:
        lines.append("## Entry points")
        for s in entries:
            doc = _doc_line(s.docstring)
            lines.append(f"- `{s.qualified_name}` {cite(s)}" + (f" — {doc}" if doc else ""))
        lines.append("")
    by_path: dict[str, list[SymbolInfo]] = {}
    for s in f.symbols:
        by_path.setdefault(s.path, []).append(s)
    lines.append("## Key files")
    for path in f.top_files():
        syms = [s for s in by_path.get(path, []) if s.kind != "module"]
        summary = f.file_docs.get(path) or next(
            (_doc_line(s.docstring) for s in by_path.get(path, []) if s.docstring), ""
        )
        names = ", ".join(f"`{s.name}`" for s in sorted(syms, key=lambda s: -s.degree)[:4])
        lines.append(
            f"- **{path}**"
            + (f" — {summary}" if summary else "")
            + (f" (defines {names})" if names else "")
        )
    lines.append("")
    top = f.top_symbols(8)
    if top:
        lines.append("## Most connected symbols")
        for s in top:
            lines.append(
                f"- `{s.qualified_name}` ({s.kind}, {s.callers} callers / {s.callees} callees) {cite(s)}"
            )
        lines.append("")
    if len(by_path) > 1:
        lines += ["## Architecture", "```mermaid", "flowchart LR"]
        files = f.top_files(6)
        ids = {p: f"F{i}" for i, p in enumerate(files)}
        for p, i in ids.items():
            lines.append(f'  {i}["{p}"]')
        for a, b in sorted(f.file_edges):
            if a in ids and b in ids and a != b:
                lines.append(f"  {ids[a]} --> {ids[b]}")
        lines.append("```")
    return "\n".join(lines).rstrip() + "\n"


def suggested_questions(f: RepoFacts) -> list[str]:
    qs = ["Give me a plain-English overview of this repository."]
    entries = f.entry_points(2)
    top = f.top_symbols(4)
    if entries:
        qs.append(f"What happens when `{entries[0].name}` is called? Trace it.")
    classes = [s for s in top if s.kind == "class"] or [s for s in f.symbols if s.kind == "class"][
        :1
    ]
    if classes:
        qs.append(f"How does `{classes[0].name}` work and who uses it?")
    funcs = [
        s for s in top if s.kind in ("function", "method") and (not entries or s != entries[0])
    ]
    if funcs:
        qs.append(f"Where is `{funcs[0].name}` defined and what does it depend on?")
    qs.append("What are the main design decisions and trade-offs in this code?")
    return qs[:4]


MAP_PROMPT = """You summarise source files for a code-understanding tool. {notice}
For each file below write 1-2 plain-English sentences on its responsibility.
Reply with JSON only: {{"files": {{"<path>": "<summary>", ...}}}}"""

REDUCE_PROMPT = """You write the overview page of a code repository for a student preparing a viva. {notice}
Use Markdown with sections: a one-paragraph summary, "## How it works" (main flow, 3-6 bullets),
"## Key files", "## Design notes". Cite code as [path:start-end] using ONLY the ranges given in
the facts. Keep it under 350 words. Do not invent files."""


async def summarize(facts: RepoFacts, llm: LLMClient, opts: CallOptions) -> str:
    skeleton = extractive_overview(facts)
    if llm.is_offline and not opts.api_key:
        return skeleton
    files = facts.top_files(8)
    by_path: dict[str, list[SymbolInfo]] = {}
    for s in facts.symbols:
        by_path.setdefault(s.path, []).append(s)
    # map: file summaries, 4 files per call
    for i in range(0, len(files), 4):
        batch = files[i : i + 4]
        payload = []
        for p in batch:
            syms = by_path.get(p, [])
            desc = "\n".join(
                f"{s.kind} {s.signature} — {_doc_line(s.docstring)}" for s in syms[:25]
            )
            payload.append(f"FILE {p}\n{desc}")
        res = await llm.complete(
            "summarize_map",
            [
                {"role": "system", "content": MAP_PROMPT.format(notice=UNTRUSTED_NOTICE)},
                {"role": "user", "content": wrap_text("file_outlines", "\n\n".join(payload))},
            ],
            opts,
            cheap=True,
            temperature=0.1,
            max_tokens=600,
            json_mode=True,
            fallback=lambda: "{}",
        )
        try:
            data = json.loads(res.text[res.text.find("{") : res.text.rfind("}") + 1])
            for p, summary in (data.get("files") or {}).items():
                if p in batch and isinstance(summary, str):
                    facts.file_docs[p] = " ".join(summary.split())[:300]
        except (ValueError, AttributeError):
            continue
    # reduce
    res = await llm.complete(
        "summarize_reduce",
        [
            {"role": "system", "content": REDUCE_PROMPT.format(notice=UNTRUSTED_NOTICE)},
            {"role": "user", "content": wrap_text("repo_facts", extractive_overview(facts))},
        ],
        opts,
        temperature=0.2,
        max_tokens=900,
        fallback=lambda: skeleton,
    )
    body = res.text.strip()
    if not body:
        return skeleton
    return f"# {facts.full_name}\n\n{body}\n\n---\n\n{skeleton.split(chr(10), 2)[2]}"

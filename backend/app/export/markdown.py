"""Markdown exports: study guide and viva report. Everything passes the redactor."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.agents.nodes.examiner import CATEGORY_LABELS
from app.agents.state import TraceStep
from app.security.redact import redact_text


@dataclass
class GuideSymbol:
    name: str
    qualified_name: str
    kind: str
    path: str
    start: int
    end: int
    docstring: str | None
    degree: int = 0


@dataclass
class GuideQA:
    question: str
    answer: str
    category: str


@dataclass
class StudyGuide:
    repo: str
    commit_sha: str
    summary_md: str
    modules: dict[str, list[GuideSymbol]]
    flows: list[list[TraceStep]] = field(default_factory=list)
    qa: list[GuideQA] = field(default_factory=list)


@dataclass
class ReportQuestion:
    text: str
    category: str
    topic: str
    status: str
    user_answer: str | None
    score: float | None
    covered: list[str]
    missed: list[str]
    incorrect: list[str]
    feedback_md: str | None
    model_answer: str
    code_refs: list[str]


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _doc(s: str | None) -> str:
    return " ".join((s or "").split())[:240]


def render_study_guide(g: StudyGuide) -> str:
    out = [
        f"# Study guide — {g.repo}",
        "",
        f"_Commit `{g.commit_sha[:7]}` · generated {_now()} by CodeAnatomy_",
        "",
        "## 1. Overview",
        "",
        g.summary_md.split("\n", 1)[1].strip()
        if g.summary_md.startswith("# ")
        else g.summary_md.strip(),
        "",
        "## 2. Modules",
        "",
    ]
    for path, syms in g.modules.items():
        out.append(f"### `{path}`")
        mod = next((s for s in syms if s.kind == "module"), None)
        if mod and _doc(mod.docstring):
            out.append(_doc(mod.docstring))
        for s in [s for s in syms if s.kind != "module"][:12]:
            doc = _doc(s.docstring)
            out.append(
                f"- **{s.kind}** `{s.qualified_name}` — `{path}:{s.start}-{s.end}`"
                + (f" — {doc}" if doc else "")
            )
        out.append("")
    if g.flows:
        out += ["## 3. Key flows", ""]
        for flow in g.flows:
            if not flow:
                continue
            out.append(f"### Starting at `{flow[0]['qualified_name']}`")
            for st in flow[:15]:
                unresolved = (
                    f" _(unresolved: {', '.join(st['unresolved'][:4])})_"
                    if st["unresolved"]
                    else ""
                )
                out.append(
                    f"{'  ' * st['depth']}{st['step']}. `{st['symbol']}` — "
                    f"`{st['file']}:{st['start']}-{st['end']}`{unresolved}"
                )
            out.append("")
    glossary = sorted(
        (
            s
            for syms in g.modules.values()
            for s in syms
            if s.kind in ("class", "function") and _doc(s.docstring)
        ),
        key=lambda s: -s.degree,
    )[:25]
    if glossary:
        out += ["## 4. Glossary", "", "| Term | Kind | Meaning | Where |", "|---|---|---|---|"]
        for s in sorted(glossary, key=lambda s: s.name.lower()):
            out.append(
                f"| `{s.name}` | {s.kind} | {_doc(s.docstring).replace('|', '/')} | `{s.path}:{s.start}` |"
            )
        out.append("")
    if g.qa:
        out += ["## 5. Likely viva questions", ""]
        for i, qa in enumerate(g.qa, 1):
            out += [
                f"**Q{i} ({CATEGORY_LABELS.get(qa.category, qa.category)}).** {qa.question}",
                "",
                f"> {qa.answer}",
                "",
            ]
    return redact_text("\n".join(out).rstrip() + "\n")


def weak_spots(questions: list[ReportQuestion]) -> dict[str, list[tuple[str, float, int]]]:
    """Average score per category and per topic (file); lowest first."""
    by_cat: dict[str, list[float]] = defaultdict(list)
    by_topic: dict[str, list[float]] = defaultdict(list)
    for q in questions:
        score = q.score if q.status == "answered" and q.score is not None else 0.0
        if q.status == "pending":
            continue
        by_cat[q.category].append(score)
        if q.topic:
            by_topic[q.topic].append(score)

    def agg(d: dict[str, list[float]]) -> list[tuple[str, float, int]]:
        return sorted(
            ((k, round(sum(v) / len(v), 1), len(v)) for k, v in d.items()),
            key=lambda t: (t[1], t[0]),
        )

    return {"categories": agg(by_cat), "topics": agg(by_topic)}


def overall_score(questions: list[ReportQuestion]) -> float:
    done = [q for q in questions if q.status != "pending"]
    if not done:
        return 0.0
    return round(
        sum((q.score or 0.0) if q.status == "answered" else 0.0 for q in done) / len(done), 1
    )


def render_viva_report(
    repo: str, commit_sha: str, difficulty: str, questions: list[ReportQuestion]
) -> str:
    ws = weak_spots(questions)
    out = [
        f"# Viva report — {repo}",
        "",
        f"_Commit `{commit_sha[:7]}` · difficulty **{difficulty}** · generated {_now()} by CodeAnatomy_",
        "",
        f"**Overall score: {overall_score(questions)}/100**",
        "",
        "## Scores by category",
        "",
    ]
    for cat, score, n in ws["categories"]:
        out.append(
            f"- {CATEGORY_LABELS.get(cat, cat)}: **{score}** ({n} question{'s' if n != 1 else ''})"
        )
    weak = [t for t in ws["topics"] if t[1] < 60]
    if weak:
        out += ["", "## Revise these files first", ""]
        out += [f"- `{topic}` — average {score}" for topic, score, _ in weak]
    out += ["", "## Questions", ""]
    for i, q in enumerate(questions, 1):
        score_label = f"{q.score:.0f}/100" if q.score is not None else q.status
        out += [
            f"### Q{i}. {q.text}",
            f"_{CATEGORY_LABELS.get(q.category, q.category)} · {score_label}_",
            "",
            "**Your answer:**",
            "",
            f"> {(q.user_answer or '(skipped)').strip()}",
            "",
        ]
        if q.covered:
            out += ["**Covered:** " + "; ".join(q.covered)]
        if q.missed:
            out += ["**Missed:** " + "; ".join(q.missed)]
        if q.incorrect:
            out += ["**Incorrect claims:** " + "; ".join(q.incorrect)]
        if q.feedback_md:
            out += ["", q.feedback_md]
        out += ["", "**Model answer:**", "", q.model_answer, ""]
        if q.code_refs:
            out += ["Code: " + ", ".join(f"`{r}`" for r in q.code_refs), ""]
    return redact_text("\n".join(out).rstrip() + "\n")

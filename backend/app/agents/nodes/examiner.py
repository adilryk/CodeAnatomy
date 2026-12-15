"""Examiner: generates viva questions (structured output) from repo facts."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.agents.deps import load_prompt
from app.llm.client import CallOptions, LLMClient
from app.security.injection import UNTRUSTED_NOTICE, wrap_text

Category = Literal[
    "what_how",
    "design_decisions",
    "trade_offs",
    "edge_cases",
    "extension",
    "testing_security",
    "ownership",
]
Difficulty = Literal["basic", "standard", "hard"]
CATEGORIES: tuple[str, ...] = (
    "what_how",
    "design_decisions",
    "trade_offs",
    "edge_cases",
    "extension",
    "testing_security",
    "ownership",
)
CATEGORY_LABELS = {
    "what_how": "What / How",
    "design_decisions": "Why / Design",
    "trade_offs": "Trade-offs",
    "edge_cases": "Edge cases",
    "extension": "Extension",
    "testing_security": "Testing & security",
    "ownership": "Ownership",
}
DIFFICULTY_MIX: dict[str, tuple[str, ...]] = {
    "basic": (
        "what_how",
        "what_how",
        "design_decisions",
        "testing_security",
        "ownership",
        "edge_cases",
    ),
    "standard": (
        "what_how",
        "design_decisions",
        "trade_offs",
        "edge_cases",
        "testing_security",
        "extension",
        "ownership",
    ),
    "hard": (
        "edge_cases",
        "trade_offs",
        "design_decisions",
        "extension",
        "testing_security",
        "what_how",
        "ownership",
    ),
}


class Question(BaseModel):
    text: str
    category: Category
    topic: str = ""
    expected_points: list[str] = Field(min_length=1, max_length=6)
    code_refs: list[str] = Field(default_factory=list)
    model_answer: str = ""

    @field_validator("category", mode="before")
    @classmethod
    def _norm(cls, v: str) -> str:
        v = str(v).lower().replace("/", "_").replace(" ", "_").replace("-", "_")
        aliases = {
            "what": "what_how",
            "how": "what_how",
            "why": "design_decisions",
            "design": "design_decisions",
            "tradeoffs": "trade_offs",
            "edge": "edge_cases",
            "testing": "testing_security",
            "security": "testing_security",
        }
        return v if v in CATEGORIES else aliases.get(v.split("_")[0], "what_how")


@dataclass
class SymbolFact:
    name: str
    qualified_name: str
    kind: str
    path: str
    start: int
    end: int
    signature: str
    docstring: str | None
    callees: list[str]
    code: str  # redacted excerpt

    @property
    def ref(self) -> str:
        return f"{self.path}:{self.start}-{self.end}"


_RST_ROLE = re.compile(r":[\w:]+:`[~.!]?([^`<]+?)(?:\s*<[^>]+>)?`")


def clean_doc(doc: str | None) -> str:
    """First sentence of a docstring with Sphinx/RST markup removed (``x`` / :meth:`x` → x)."""
    text = _RST_ROLE.sub(r"\1", " ".join((doc or "").split()))
    text = text.replace("``", "").replace("`", "")
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    return (m.group(1) if m else text)[:200]


def _doc(s: SymbolFact) -> str:
    return clean_doc(s.docstring)


def _code_points(s: SymbolFact) -> list[str]:
    pts = []
    if re.search(r"\b(if|guard)\b.*\b(None|null|nil|not|!|==|is)\b", s.code):
        pts.append("Describes the guard/validation checks on its inputs")
    if re.search(r"\b(raise|throw|except|catch|err\s*!=|panic)\b", s.code):
        pts.append("Explains how errors are raised or handled")
    if re.search(r"\breturn\b", s.code):
        pts.append("States what it returns and when")
    return pts


def offline_questions(
    symbols: list[SymbolFact], n: int, difficulty: str, focus: str | None
) -> list[Question]:
    pool = [s for s in symbols if s.kind != "module"] or symbols
    unique: dict[str, SymbolFact] = {}
    for sym in pool:  # one question topic per name, ranking order kept
        unique.setdefault(sym.name, sym)
    pool = list(unique.values())
    if focus:
        focused = [s for s in pool if focus in s.path or focus == s.name]
        pool = focused or pool
    mix = DIFFICULTY_MIX.get(difficulty, DIFFICULTY_MIX["standard"])
    if focus in CATEGORIES:
        mix = (focus,)
    out: list[Question] = []
    for i in range(n):
        if not pool:
            break
        s = pool[i % len(pool)]
        cat = mix[i % len(mix)]
        callees = [c.split(".")[-1] for c in s.callees][:4]
        calls_point = (
            f"Mentions that it calls {', '.join(callees)}"
            if callees
            else "Explains that it does its work without calling other project code"
        )
        purpose = f"States the purpose of `{s.name}`" + (f" ({_doc(s)})" if _doc(s) else "")
        templates: dict[str, tuple[str, list[str]]] = {
            "what_how": (
                f"Walk me through what happens when `{s.name}` is called.",
                [purpose, calls_point, *(_code_points(s)[:2])],
            ),
            "design_decisions": (
                f"Why is `{s.name}` designed the way it is ({s.kind} in `{s.path}`)? What alternatives did you consider?",
                [
                    purpose,
                    "Justifies the structure (responsibility, separation of concerns)",
                    "Names at least one realistic alternative design",
                    "Explains why this choice fits the project",
                ],
            ),
            "trade_offs": (
                f"What are the trade-offs and limits of `{s.name}` (performance, scalability, failure modes)?",
                [
                    "Identifies a performance or scalability limit",
                    "Identifies a failure mode or dependency risk",
                    calls_point,
                    "Suggests a mitigation",
                ],
            ),
            "edge_cases": (
                f"What happens in `{s.name}` if its input is empty or invalid, or a dependency fails?",
                [
                    *(_code_points(s) or ["Identifies which inputs are not validated"]),
                    "Describes the behaviour for an empty / missing input",
                    "Describes what happens when a called dependency fails",
                ],
            ),
            "extension": (
                f"How would you extend `{s.name}` to support a new requirement without breaking callers?",
                [
                    "Proposes a concrete change location in the code",
                    "Keeps the existing interface stable",
                    "Mentions tests to add for the new behaviour",
                ],
            ),
            "testing_security": (
                f"How would you test `{s.name}`, and what security concerns apply to it?",
                [
                    "Describes a unit test with a concrete input and expected result",
                    "Mentions mocking/isolating dependencies"
                    if callees
                    else "Mentions boundary / invalid-input tests",
                    "Names a relevant security concern (validation, secrets, injection, auth)",
                ],
            ),
            "ownership": (
                f"Which part of `{s.path}` was hardest to get right, and how would you improve it now?",
                [
                    "Names a specific function or decision in the file",
                    "Explains why it was difficult",
                    "Proposes a concrete improvement",
                ],
            ),
        }
        text, points = templates[cat]
        sig = " ".join(s.signature.split())
        if len(sig) > 110:
            sig = sig[: sig.rfind(",", 0, 110)] + ", …)"
        answer = f"`{s.name}` [{s.ref}]" + (
            f" — {_doc(s).rstrip('.')}." if _doc(s) else f" is defined as `{sig}`."
        )
        if callees:
            answer += f" It calls {', '.join(callees)}."
        out.append(
            Question(
                text=text,
                category=cat,
                topic=s.path,
                expected_points=points[:5],
                code_refs=[s.ref],
                model_answer=answer,
            )
        )
    return out


def _facts_block(summary: str, symbols: list[SymbolFact]) -> str:
    parts = [summary[:3000]]
    for s in symbols[:16]:
        parts.append(
            f"### {s.kind} {s.qualified_name} [{s.ref}]\n{s.signature}\n{_doc(s)}\n"
            f"calls: {', '.join(s.callees[:8])}\n{s.code[:900]}"
        )
    return "\n\n".join(parts)


async def generate_questions(
    llm: LLMClient,
    opts: CallOptions,
    summary: str,
    symbols: list[SymbolFact],
    n: int,
    difficulty: str,
    focus: str | None,
) -> list[Question]:
    offline = offline_questions(symbols, n, difficulty, focus)
    if llm.is_offline and not opts.api_key:
        return offline
    system = load_prompt("examiner").format(notice=UNTRUSTED_NOTICE, n=n, difficulty=difficulty)
    user = wrap_text("repo_facts", _facts_block(summary, symbols))
    if focus:
        user += f"\n\nFocus the questions on: {focus}"
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    for _ in range(2):
        res = await llm.complete(
            "examiner",
            messages,
            opts,
            temperature=0.5,
            max_tokens=2500,
            json_mode=True,
            fallback=lambda: json.dumps({"questions": [q.model_dump() for q in offline]}),
        )
        try:
            data = json.loads(res.text[res.text.find("{") : res.text.rfind("}") + 1])
            qs = [Question.model_validate(q) for q in data["questions"]][:n]
            if qs:
                return qs
        except (ValueError, KeyError, TypeError, ValidationError):
            messages.append(
                {"role": "user", "content": "Reply with valid JSON matching the schema only."}
            )
    return offline

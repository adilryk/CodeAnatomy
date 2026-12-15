import csv
import io

import pytest

from app.agents.citations import parse_citations, verify_answer
from app.agents.nodes.examiner import Question, SymbolFact, offline_questions
from app.agents.nodes.grader import offline_grade, rubric_score
from app.agents.nodes.router import heuristic_route, parse_router_json
from app.export.anki import Card, render_anki_csv
from app.export.markdown import ReportQuestion, overall_score, render_viva_report, weak_spots
from app.indexing.chunker import (
    MAX_TOKENS,
    chunk_parsed_file,
    chunk_text_file,
    search_text,
    split_identifier,
)
from app.parsing.languages.python import PythonExtractor
from app.retrieval.hybrid import cap_tokens, mentioned_names, rrf
from app.retrieval.types import RetrievedChunk

FILES = {
    "app/auth.py": ["def login(user):", "    token = issue(user)", "    return token"],
    "app/db.py": ["class Repo:", "    def find(self): ..."],
}
PATHS = set(FILES)


def test_parse_citations():
    cs = parse_citations("see [app/auth.py:1-3] and [app/db.py:2] and [app/auth.py:1-3]")
    assert [(c.path, c.start, c.end) for c in cs] == [("app/auth.py", 1, 3), ("app/db.py", 2, 2)]


def test_verifier_accepts_valid_answer():
    r = verify_answer("`login` issues a token via `issue` [app/auth.py:1-3].", FILES, PATHS)
    assert r.ok and len(r.citations) == 1


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("`login` lives in [app/nope.py:1-2].", "does not exist"),
        ("`login` [app/auth.py:2-40].", "outside the file"),
        ("`refresh_token` is defined at [app/auth.py:1-3].", "does not appear"),
        ("The login function issues tokens.", "no [path:start-end]"),
    ],
)
def test_verifier_rejects(answer, problem):
    r = verify_answer(answer, FILES, PATHS)
    assert not r.ok and any(problem in p for p in r.problems)


def test_verifier_normalises_suffix_paths():
    r = verify_answer("`find` [db.py:1-2]", FILES, PATHS)
    assert r.ok and "[app/db.py:1-2]" in r.text


def test_rrf_is_deterministic_and_fuses():
    fused = rrf([[1, 2, 3], [3, 1, 4]])
    assert [d for d, _ in fused] == [1, 3, 2, 4]
    assert fused[0][1] == pytest.approx(1 / 61 + 1 / 62)
    assert rrf([]) == []


def test_mentioned_names_and_cap():
    paths, names = mentioned_names(
        "What does `AuthService.login` in app/services.py call? and get_user"
    )
    assert paths == ["app/services.py"] and names[:2] == ["login", "get_user"]
    chunks = [RetrievedChunk(i, "a", 1, 2, "x", None, "t", 5000) for i in range(4)]
    assert len(cap_tokens(chunks, 12000)) == 2


def test_identifier_splitting():
    assert split_identifier("getUserByID") == ["get", "user", "by", "id"]
    assert split_identifier("snake_case_name") == ["snake", "case", "name"]
    assert "get user by id" in " ".join(search_text("getUserByID").split()[1:])


def test_chunker_symbols_headers_and_oversize():
    body = "\n".join(
        f"    x{i} = compute_value_{i}(a, b, c)  # some commentary here" for i in range(200)
    )
    src = f'class A:\n    """Doc."""\n    def small(self):\n        return 1\n\ndef big():\n{body}\n    return x0\n'
    pf = PythonExtractor().extract(src.encode(), "m.py")
    chunks = chunk_parsed_file(pf, src)
    names = [c.symbol_qualified_name for c in chunks]
    assert "m.A" in names and "m.A.small" not in names  # tiny method folded into class
    big = [c for c in chunks if c.symbol_qualified_name == "m.big"]
    assert len(big) > 1 and all(c.tokens <= MAX_TOKENS + 120 for c in big)
    assert big[0].start_line == 6 and big[-1].end_line == pf.loc
    assert chunks[0].text.startswith("# path: m.py  lines: 1-4  symbol: m.A  lang: python")
    lines = src.split("\n")
    for c in chunks:
        assert c.text.split("\n", 1)[1] == "\n".join(lines[c.start_line - 1 : c.end_line])


def test_text_chunker_markdown_sections():
    md = "# Title\nintro\n\n## Usage\nrun it\n"
    chunks = chunk_text_file("README.md", md, "markdown")
    assert [(c.start_line, c.end_line) for c in chunks] == [(1, 2), (4, 5)]


def test_router_heuristics():
    assert heuristic_route("What happens when `login` is called?").intent == "trace"
    assert heuristic_route("Where is UserRepo defined?").intent == "locate"
    assert heuristic_route("Give me an overview of the architecture").intent == "overview"
    r = heuristic_route("How does AuthService.login work?")
    assert r.intent == "explain" and r.entry_symbol == "AuthService.login"
    assert (
        parse_router_json('```json\n{"intent":"bogus","entry_symbol":"x"}\n```').intent == "explain"
    )


def _fact(name="login", callees=("find_user", "verify")):
    return SymbolFact(
        name,
        f"app.{name}",
        "function",
        "app/a.py",
        1,
        9,
        f"def {name}()",
        "Logs a user in.",
        list(callees),
        "if user is None:\n    raise ValueError()\nreturn token",
    )


def test_offline_examiner_covers_categories_and_validates():
    qs = offline_questions([_fact(), _fact("save", ()), _fact("load")], 7, "standard", None)
    assert len(qs) == 7 and len({q.category for q in qs}) >= 4
    assert all(3 <= len(q.expected_points) <= 5 and q.code_refs == ["app/a.py:1-9"] for q in qs)
    assert (
        Question.model_validate({"text": "t", "category": "Why", "expected_points": ["a"]}).category
        == "design_decisions"
    )


def test_grading_arithmetic():
    assert rubric_score(2, 4) == 50.0 and rubric_score(0, 0) == 0.0
    g = offline_grade(
        "It calls find_user and verify, then returns the token",
        [
            "Mentions that it calls find_user, verify",
            "States what it returns and when",
            "Describes caching layer eviction",
        ],
    )
    assert g.score == pytest.approx(66.7) and g.missed == ["Describes caching layer eviction"]


def test_report_weak_spots_and_anki_roundtrip():
    qs = [
        ReportQuestion(
            "Q1", "what_how", "a.py", "answered", "x", 80.0, ["p"], [], [], "ok", "m", ["a.py:1-2"]
        ),
        ReportQuestion(
            "Q2", "edge_cases", "b.py", "skipped", None, 0.0, [], ["p"], [], None, "m", []
        ),
        ReportQuestion(
            "Q3", "edge_cases", "b.py", "pending", None, None, [], [], [], None, "m", []
        ),
    ]
    assert overall_score(qs) == 40.0
    ws = weak_spots(qs)
    assert ws["topics"][0] == ("b.py", 0.0, 1)
    md = render_viva_report("o/r", "abcdef123", "standard", qs)
    assert "Revise these files first" in md and "`b.py`" in md
    text = render_anki_csv(
        [Card('Say "hi", then\nleave', "Answer, with comma [a.py:1-2]", ["what how"])]
    )
    assert text.startswith("\ufeff")
    rows = list(csv.reader(io.StringIO(text[1:])))
    assert rows[1] == ['Say "hi", then\nleave', "Answer, with comma [a.py:1-2]", "what_how"]


def test_light_stemming_and_test_path_filter():
    import re

    from app.indexing.chunker import light_stem
    from app.retrieval.fts import TEST_PATH_RE, mentions_tests, query_terms

    assert {light_stem(w) for w in ("dispatches", "dispatching", "dispatched")} == {"dispatch"}
    assert light_stem("class") == "class" and light_stem("uses") == "uses"
    assert "dispatch" in query_terms("How does the router dispatch requests?")
    for p in (
        "mux_test.go",
        "tests/test_api.py",
        "src/a.spec.ts",
        "pkg/__tests__/x.js",
        "conftest.py",
    ):
        assert re.search(TEST_PATH_RE, p, re.I), p
    for p in ("mux.go", "src/testing_utils_impl.py", "app/contest.py", "src/latest.ts"):
        assert not re.search(TEST_PATH_RE, p, re.I), p
    assert mentions_tests("How would you test login?") and not mentions_tests(
        "How does login work?"
    )


def test_chunk_doc_comment_is_indexed_but_not_cited():
    from app.parsing.languages import extractor_for

    src = "package mux\n\n// ServeHTTP dispatches the handler registered in the matched route.\nfunc ServeHTTP() {}\n"
    pf = extractor_for("go").extract(src.encode(), "mux.go")
    chunk = next(c for c in chunk_parsed_file(pf, src) if c.symbol_name == "ServeHTTP")
    assert chunk.start_line == 4 and "dispatches" not in chunk.text
    assert "dispatch" in chunk.search_text.split() and "dispatches" in chunk.embed_text


def test_offline_examiner_has_no_duplicate_topics():
    qs = offline_questions(
        [_fact("unsign"), _fact("unsign"), _fact("sign"), _fact("dumps")], 3, "standard", None
    )
    assert [q.text.split("`")[1] for q in qs] == ["unsign", "sign", "dumps"]

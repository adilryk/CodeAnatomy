"""Regenerate expected_symbols.json / expected_edges.json for the fixture repos.

Run from backend/:  uv run python -m tests.fixtures.gen_expected
Review the diff by hand before committing – these files are golden data.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.ingestion.extract import load_directory
from app.parsing import parse_source_files
from app.parsing.callgraph import build_call_graph
from app.security.limits import IngestLimits

ROOT = Path(__file__).parent / "repos"


def snapshot(repo: Path) -> tuple[list[dict[str, object]], list[list[object]]]:
    parsed = parse_source_files(load_directory(str(repo), IngestLimits()).files)
    symbols = [
        {"path": pf.path, "qualified_name": s.qualified_name, "kind": s.kind,
         "start_line": s.start_line, "end_line": s.end_line}
        for pf in parsed for s in pf.symbols
    ]
    edges = [
        [e.kind, e.caller[1], e.callee[1] if e.callee else None, e.callee_name, e.line]
        for e in build_call_graph(parsed).edges
    ]
    return symbols, edges


def main() -> None:
    for repo in sorted(p for p in ROOT.iterdir() if p.is_dir()):
        symbols, edges = snapshot(repo)
        out = ROOT.parent / "expected" / repo.name
        out.mkdir(parents=True, exist_ok=True)
        (out / "expected_symbols.json").write_text(json.dumps(symbols, indent=1) + "\n")
        (out / "expected_edges.json").write_text(json.dumps(edges, indent=1) + "\n")
        print(f"{repo.name}: {len(symbols)} symbols, {len(edges)} edges")


if __name__ == "__main__":
    main()

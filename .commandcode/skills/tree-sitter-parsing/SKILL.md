---
name: tree-sitter-parsing
description: Use when implementing or changing code parsing in CodeAnatomy - Tree-sitter setup, per-language symbol extractors, imports, call-graph edges, and parser fixtures/tests.
---
# Tree-sitter parsing & call graph

## Contract (backend/app/parsing/)
```python
class LanguageExtractor(Protocol):
    language: str
    def extract(self, source: bytes, path: str) -> ParsedFile: ...

@dataclass
class ParsedFile:
    symbols: list[Symbol]   # name, qualified_name, kind, start_line, end_line (1-based, inclusive), signature, docstring, parent
    imports: list[Import]   # module, names, alias, line
    calls: list[CallSite]   # caller_qualified_name, callee_name (raw text), receiver, line
```
- Use `tree-sitter` + `tree-sitter-language-pack`. Create one parser per language and reuse it.
- Convert byte offsets → line numbers once; never re-split source per node.
- Parse errors: Tree-sitter returns partial trees. Keep what parsed, log `parse_errors` count, never crash.
- Skip files >1 MB, binaries, generated/minified code (long-line heuristic).

## Extraction rules
- Symbols: module, class, function, method (incl. async, decorated, nested, static). Lambdas ignored. `qualified_name = module.Class.method`.
- Docstring: Python first string literal; JS/TS leading JSDoc; Java/Go leading comment block.
- Order of language support: Python → JS/TS → Java → Go → C/C++. One language per task.

## Call-graph resolution (`callgraph.py`) — in this order
1. Local/nested definition in same scope
2. `self.`/`this.` → method on enclosing class (walk bases)
3. Imported name/alias → target module symbol
4. Same-module symbol
5. Unique global symbol name in snapshot
6. Otherwise: store edge with `callee_symbol_id = NULL`, `callee_name` set → shown as **unresolved** in traces. Never drop edges.
Also emit `import` and `inherit` edges.

## Tests (required)
- Fixture repos in `tests/fixtures/repos/` + `expected_symbols.json` / `expected_edges.json`.
- Every extractor test covers: function, method, nested class, async, decorator, import alias, inheritance, unresolved call, syntax-error file.
- Property: every symbol's line range is within the file and `start<=end`.
- Perf budget: 50k LOC parsed < 60 s on one core.

## Don'ts
No regex parsing of source. No executing or importing analysed code. No network in parser code.

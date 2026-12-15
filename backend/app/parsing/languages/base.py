"""Shared machinery for scope-tracking extractors."""

from __future__ import annotations

from dataclasses import dataclass, field

from tree_sitter import Node

from app.parsing.symbols import CallSite, Import, ParsedFile, Symbol, SymbolKind
from app.parsing.treesitter import count_errors, line_range, module_name, parse


@dataclass
class Scope:
    qualified_name: str
    kind: SymbolKind


@dataclass
class ExtractContext:
    source: bytes
    parsed: ParsedFile
    scopes: list[Scope] = field(default_factory=list)

    @property
    def current(self) -> Scope:
        return self.scopes[-1]

    def enclosing_class(self) -> Scope | None:
        for s in reversed(self.scopes):
            if s.kind == "class":
                return s
        return None

    def add_symbol(
        self,
        node: Node,
        name: str,
        kind: SymbolKind,
        signature: str = "",
        docstring: str | None = None,
        bases: list[str] | None = None,
        range_node: Node | None = None,
        qualified_name: str | None = None,
    ) -> Symbol:
        start, end = line_range(range_node or node)
        parent = self.current.qualified_name
        sym = Symbol(
            name=name,
            qualified_name=qualified_name or f"{parent}.{name}",
            kind=kind,
            start_line=start,
            end_line=end,
            signature=signature,
            docstring=docstring,
            parent=parent,
            bases=bases or [],
        )
        self.parsed.symbols.append(sym)
        return sym

    def add_call(self, callee: str, receiver: str | None, node: Node) -> None:
        if not callee:
            return
        self.parsed.calls.append(
            CallSite(self.current.qualified_name, callee, receiver or None, node.start_point[0] + 1)
        )

    def add_import(self, imp: Import) -> None:
        self.parsed.imports.append(imp)


class BaseExtractor:
    language: str = ""
    grammar: str = ""

    def module_for(self, path: str) -> str:
        return module_name(path)

    def extract(self, source: bytes, path: str) -> ParsedFile:
        tree = parse(self.grammar or self.language, source)
        root = tree.root_node
        module = self.module_for_tree(path, root)
        loc = source.count(b"\n") + (0 if source.endswith(b"\n") or not source else 1)
        parsed = ParsedFile(path=path, language=self.language, module=module, loc=loc)
        parsed.parse_errors = count_errors(root)
        mod = Symbol(
            name=module.rsplit(".", 1)[-1] or path,
            qualified_name=module,
            kind="module",
            start_line=1,
            end_line=max(1, loc),
            signature=path,
            docstring=self.module_doc(root),
        )
        parsed.symbols.append(mod)
        ctx = ExtractContext(source=source, parsed=parsed, scopes=[Scope(module, "module")])
        self.visit_children(root, ctx)
        return parsed

    def module_for_tree(self, path: str, root: Node) -> str:
        return self.module_for(path)

    def module_doc(self, root: Node) -> str | None:
        return None

    def visit_children(self, node: Node, ctx: ExtractContext) -> None:
        for child in node.children:
            self.visit(child, ctx)

    def visit(self, node: Node, ctx: ExtractContext) -> None:
        raise NotImplementedError

    def in_scope(
        self, ctx: ExtractContext, sym: Symbol, body: Node | None, include_self: bool = False
    ) -> None:
        """Visit ``body`` with ``sym`` as the current scope.

        ``include_self`` visits the body node itself (e.g. an arrow function whose body is a
        bare expression); otherwise only its children are visited.
        """
        if body is None:
            return
        ctx.scopes.append(Scope(sym.qualified_name, sym.kind))
        try:
            if include_self:
                self.visit(body, ctx)
            else:
                self.visit_children(body, ctx)
        finally:
            ctx.scopes.pop()

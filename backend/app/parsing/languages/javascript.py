"""JavaScript / TypeScript / TSX extractor."""

from __future__ import annotations

import posixpath
import re

from tree_sitter import Node

from app.parsing.languages.base import BaseExtractor, ExtractContext
from app.parsing.symbols import Import, SymbolKind
from app.parsing.treesitter import first_line, module_name, text

_FUNC_VALUES = ("arrow_function", "function_expression", "function", "generator_function")
_BLOCKS = ("statement_block", "class_body")
_TRAIL = re.compile(r"\s*(?:=>)?\s*\{?\s*$")


def _jsdoc(node: Node) -> str | None:
    target = (
        node.parent if node.parent is not None and node.parent.type == "export_statement" else node
    )
    prev = target.prev_sibling
    if prev is None or prev.type != "comment":
        return None
    raw = text(prev)
    if not raw.startswith("/**"):
        return None
    if target.start_point[0] - prev.end_point[0] > 1:
        return None
    lines = [ln.strip().lstrip("*").strip() for ln in raw[3:-2].splitlines()]
    doc = "\n".join(ln for ln in lines if ln).strip()
    return doc or None


def _string_literal(node: Node | None) -> str:
    if node is None:
        return ""
    for c in node.named_children:
        if c.type == "string_fragment":
            return text(c)
    return text(node).strip("\"'`")


def _callee(func: Node) -> tuple[str, str | None]:
    if func.type == "identifier":
        return text(func), None
    if func.type == "member_expression":
        prop = func.child_by_field_name("property")
        obj = func.child_by_field_name("object")
        return text(prop), text(obj) if obj is not None else None
    return "", None


class JavaScriptExtractor(BaseExtractor):
    language = "javascript"
    grammar = "javascript"

    def __init__(self, language: str = "javascript") -> None:
        self.language = language
        self.grammar = language

    def module_doc(self, root: Node) -> str | None:
        first = root.children[0] if root.children else None
        if first is not None and first.type == "comment" and text(first).startswith("/**"):
            return text(first)[3:-2].strip(" *\n") or None
        return None

    def _resolve_spec(self, spec: str, path: str) -> str:
        if spec.startswith("."):
            joined = posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
            return module_name(joined)
        return spec

    def visit(self, node: Node, ctx: ExtractContext) -> None:
        t = node.type
        if t in ("function_declaration", "generator_function_declaration"):
            name = text(node.child_by_field_name("name"))
            self._function(node, ctx, name, node)
            return
        if t in ("class_declaration", "abstract_class_declaration", "class"):
            self._class(node, ctx)
            return
        if t == "method_definition":
            name = text(node.child_by_field_name("name"))
            self._function(node, ctx, name, node, kind="method")
            return
        if t in ("public_field_definition", "field_definition"):
            value = node.child_by_field_name("value")
            if value is not None and value.type in _FUNC_VALUES:
                name = text(
                    node.child_by_field_name("name") or node.child_by_field_name("property")
                )
                self._function(value, ctx, name, node, kind="method")
                return
        if t == "variable_declarator":
            value = node.child_by_field_name("value")
            name_node = node.child_by_field_name("name")
            if (
                value is not None
                and value.type in _FUNC_VALUES
                and name_node is not None
                and name_node.type == "identifier"
            ):
                parent = node.parent
                rng = (
                    parent
                    if parent is not None
                    and parent.type in ("lexical_declaration", "variable_declaration")
                    else node
                )
                self._function(value, ctx, text(name_node), rng)
                return
            if value is not None and value.type == "call_expression":
                self._maybe_require(node, value, ctx)
        if t == "import_statement":
            self._import(node, ctx)
            return
        if t == "call_expression":
            func = node.child_by_field_name("function")
            if func is not None:
                callee, receiver = _callee(func)
                ctx.add_call(callee, receiver, node)
        if t == "new_expression":
            ctor = node.child_by_field_name("constructor")
            if ctor is not None:
                callee, receiver = _callee(ctor)
                ctx.add_call(callee, receiver, node)
        self.visit_children(node, ctx)

    def _function(
        self, fn: Node, ctx: ExtractContext, name: str, range_node: Node, kind: str = "function"
    ) -> None:
        if not name:
            self.visit_children(fn, ctx)
            return
        body = fn.child_by_field_name("body")
        header_end = body.start_byte if body is not None else fn.end_byte
        header = ctx.source[range_node.start_byte : header_end].decode("utf-8", "replace")
        sym_kind: SymbolKind = (
            "method" if kind == "method" or ctx.current.kind == "class" else "function"
        )
        sym = ctx.add_symbol(
            fn,
            name,
            sym_kind,
            first_line(_TRAIL.sub("", header)),
            _jsdoc(range_node),
            range_node=range_node,
        )
        params = fn.child_by_field_name("parameters")
        if params is not None:
            self.visit_children(params, ctx)
        if body is not None:
            self.in_scope(ctx, sym, body, include_self=body.type not in _BLOCKS)

    def _class(self, node: Node, ctx: ExtractContext) -> None:
        name = text(node.child_by_field_name("name"))
        body = node.child_by_field_name("body")
        bases: list[str] = []
        for c in node.children:
            if c.type == "class_heritage":
                for clause in c.children:
                    if clause.type == "extends_clause":
                        bases += [
                            text(v)
                            for v in clause.named_children
                            if v.type in ("identifier", "member_expression")
                        ]
                    elif clause.type in ("identifier", "member_expression"):  # JS grammar
                        bases.append(text(clause))
        if not name:
            self.visit_children(node, ctx)
            return
        header = ctx.source[node.start_byte : body.start_byte if body else node.end_byte]
        sym = ctx.add_symbol(
            node, name, "class", first_line(header.decode("utf-8", "replace")), _jsdoc(node), bases
        )
        self.in_scope(ctx, sym, body)

    def _import(self, node: Node, ctx: ExtractContext) -> None:
        spec = self._resolve_spec(
            _string_literal(node.child_by_field_name("source")), ctx.parsed.path
        )
        line = node.start_point[0] + 1
        names: list[str] = []
        aliases: dict[str, str] = {}
        alias: str | None = None
        for c in node.children:
            if c.type != "import_clause":
                continue
            for part in c.named_children:
                if part.type == "identifier":  # default import
                    aliases[text(part)] = "default"
                    names.append("default")
                elif part.type == "namespace_import":
                    ids = [x for x in part.named_children if x.type == "identifier"]
                    alias = text(ids[0]) if ids else None
                elif part.type == "named_imports":
                    for s in part.named_children:
                        if s.type != "import_specifier":
                            continue
                        orig = text(s.child_by_field_name("name"))
                        local = text(s.child_by_field_name("alias")) or orig
                        names.append(orig)
                        aliases[local] = orig
        ctx.add_import(Import(module=spec, names=names, alias=alias, line=line, aliases=aliases))

    def _maybe_require(self, decl: Node, call: Node, ctx: ExtractContext) -> None:
        func = call.child_by_field_name("function")
        if func is None or text(func) != "require":
            return
        args = call.child_by_field_name("arguments")
        strings = [a for a in (args.named_children if args else []) if a.type == "string"]
        if not strings:
            return
        spec = self._resolve_spec(_string_literal(strings[0]), ctx.parsed.path)
        name_node = decl.child_by_field_name("name")
        line = decl.start_point[0] + 1
        if name_node is not None and name_node.type == "identifier":
            ctx.add_import(Import(module=spec, names=[], alias=text(name_node), line=line))
        elif name_node is not None and name_node.type == "object_pattern":
            aliases = {}
            for p in name_node.named_children:
                if p.type == "shorthand_property_identifier_pattern":
                    aliases[text(p)] = text(p)
                elif p.type == "pair_pattern":
                    aliases[text(p.child_by_field_name("value"))] = text(
                        p.child_by_field_name("key")
                    )
            ctx.add_import(
                Import(
                    module=spec,
                    names=list(aliases.values()),
                    alias=None,
                    line=line,
                    aliases=aliases,
                )
            )

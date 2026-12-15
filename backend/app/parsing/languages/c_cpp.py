"""C / C++ extractor: functions, classes/structs, out-of-class methods, #includes, calls."""

from __future__ import annotations

import posixpath

from tree_sitter import Node

from app.parsing.languages.base import BaseExtractor, ExtractContext, Scope
from app.parsing.languages.golang import _line_comment_doc
from app.parsing.symbols import Import
from app.parsing.treesitter import first_line, module_name, text

_DECLARATORS = (
    "pointer_declarator",
    "reference_declarator",
    "function_declarator",
    "parenthesized_declarator",
)


def _func_name(declarator: Node | None) -> str:
    """Drill through pointer/reference declarators to the function's name."""
    node = declarator
    while node is not None and node.type in _DECLARATORS:
        node = node.child_by_field_name("declarator")
    return text(node)


def _doc(node: Node) -> str | None:
    prev = node.prev_sibling
    if (
        prev is not None
        and prev.type == "comment"
        and text(prev).startswith("/*")
        and node.start_point[0] - prev.end_point[0] <= 1
    ):
        return text(prev).strip("/*! \n").replace("\n *", "\n").strip() or None
    return _line_comment_doc(node)


class CExtractor(BaseExtractor):
    def __init__(self, language: str = "c") -> None:
        self.language = language
        self.grammar = language

    def visit(self, node: Node, ctx: ExtractContext) -> None:
        t = node.type
        if (
            t in ("class_specifier", "struct_specifier")
            and node.child_by_field_name("body") is not None
        ):
            name = text(node.child_by_field_name("name"))
            body = node.child_by_field_name("body")
            if not name:
                self.visit_children(node, ctx)
                return
            bases = []
            for c in node.children:
                if c.type == "base_class_clause":
                    bases += [
                        text(x)
                        for x in c.named_children
                        if x.type in ("type_identifier", "qualified_identifier")
                    ]
            sym = ctx.add_symbol(
                node, name, "class", first_line(f"{t.split('_')[0]} {name}"), _doc(node), bases
            )
            self.in_scope(ctx, sym, body)
            return
        if t == "function_definition":
            decl = node.child_by_field_name("declarator")
            full = _func_name(decl)
            body = node.child_by_field_name("body")
            header = ctx.source[node.start_byte : body.start_byte if body else node.end_byte]
            sig = first_line(header.decode("utf-8", "replace"))
            if "::" in full:  # out-of-class method definition: Class::method
                owner, _, name = full.rpartition("::")
                owner_qn = f"{ctx.current.qualified_name}.{owner.replace('::', '.')}"
                ctx.scopes.append(Scope(owner_qn, "class"))
                try:
                    sym = ctx.add_symbol(node, name, "method", sig, _doc(node))
                finally:
                    ctx.scopes.pop()
            else:
                kind = "method" if ctx.current.kind == "class" else "function"
                sym = ctx.add_symbol(node, full, kind, sig, _doc(node))  # type: ignore[arg-type]
            self.in_scope(ctx, sym, body)
            return
        if t == "preproc_include":
            path_node = node.child_by_field_name("path")
            raw = text(path_node)
            if raw.startswith('"'):
                joined = posixpath.normpath(
                    posixpath.join(posixpath.dirname(ctx.parsed.path), raw.strip('"'))
                )
                ctx.add_import(Import(module_name(joined), ["*"], None, node.start_point[0] + 1))
            else:
                ctx.add_import(Import(raw.strip("<>"), ["*"], None, node.start_point[0] + 1))
            return
        if t == "call_expression":
            func = node.child_by_field_name("function")
            if func is not None:
                if func.type in ("identifier", "qualified_identifier"):
                    full = text(func)
                    recv, _, name = full.rpartition("::")
                    ctx.add_call(name, recv or None, node)
                elif func.type == "field_expression":
                    ctx.add_call(
                        text(func.child_by_field_name("field")),
                        text(func.child_by_field_name("argument")),
                        node,
                    )
        self.visit_children(node, ctx)

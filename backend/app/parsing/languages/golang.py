"""Go extractor: types (struct/interface), funcs, methods (receiver-qualified), imports, calls.

A Go package is a directory, so the module name is the directory path.
"""

from __future__ import annotations

from pathlib import PurePosixPath

from tree_sitter import Node

from app.parsing.languages.base import BaseExtractor, ExtractContext, Scope
from app.parsing.symbols import Import
from app.parsing.treesitter import first_line, text


def _line_comment_doc(node: Node) -> str | None:
    lines: list[str] = []
    prev = node.prev_sibling
    expected = node.start_point[0] - 1
    while prev is not None and prev.type == "comment" and prev.end_point[0] == expected:
        lines.insert(0, text(prev).lstrip("/").strip())
        expected = prev.start_point[0] - 1
        prev = prev.prev_sibling
    return "\n".join(lines) or None


def _receiver_type(params: Node | None) -> str:
    if params is None:
        return ""
    for p in params.named_children:
        typ = p.child_by_field_name("type")
        if typ is not None:
            return text(typ).lstrip("*").split("[")[0]
    return ""


def _receiver_var(params: Node | None) -> str:
    if params is None:
        return ""
    for p in params.named_children:
        name = p.child_by_field_name("name")
        if name is not None:
            return text(name)
    return ""


class GoExtractor(BaseExtractor):
    language = "go"
    grammar = "go"

    def module_for(self, path: str) -> str:
        parent = PurePosixPath(path).parent
        return ".".join(parent.parts) if parent.parts else PurePosixPath(path).stem

    def module_for_tree(self, path: str, root: Node) -> str:
        """Files in the repo root share their declared package (e.g. gorilla/mux -> ``mux``)."""
        if PurePosixPath(path).parent.parts:
            return self.module_for(path)
        for child in root.children:
            if child.type == "package_clause":
                for c in child.named_children:
                    if c.type == "package_identifier":
                        return text(c)
        return self.module_for(path)

    def visit(self, node: Node, ctx: ExtractContext) -> None:
        t = node.type
        if t == "type_spec":
            typ = node.child_by_field_name("type")
            if typ is not None and typ.type in ("struct_type", "interface_type"):
                decl = node.parent if node.parent is not None else node
                rng = (
                    decl
                    if decl.type == "type_declaration" and len(decl.named_children) == 1
                    else node
                )
                ctx.add_symbol(
                    node,
                    text(node.child_by_field_name("name")),
                    "class",
                    first_line(
                        f"type {text(node.child_by_field_name('name'))} {typ.type.split('_')[0]}"
                    ),
                    _line_comment_doc(rng),
                    range_node=rng,
                )
            return
        if t in ("function_declaration", "method_declaration"):
            name = text(node.child_by_field_name("name"))
            body = node.child_by_field_name("body")
            header = ctx.source[node.start_byte : body.start_byte if body else node.end_byte]
            sig = first_line(header.decode("utf-8", "replace").rstrip(" {"))
            if t == "method_declaration":
                receiver = node.child_by_field_name("receiver")
                recv = _receiver_type(receiver)
                recv_var = _receiver_var(receiver)
                owner = (
                    f"{ctx.current.qualified_name}.{recv}" if recv else ctx.current.qualified_name
                )
                ctx.scopes.append(Scope(owner, "class"))
                try:
                    sym = ctx.add_symbol(node, name, "method", sig, _line_comment_doc(node))
                finally:
                    ctx.scopes.pop()
                before = len(ctx.parsed.calls)
                self.in_scope(ctx, sym, body)
                # the receiver variable plays the role of `self`
                for call in ctx.parsed.calls[before:]:
                    if recv_var and call.receiver == recv_var:
                        call.receiver = "self"
                return
            sym = ctx.add_symbol(node, name, "function", sig, _line_comment_doc(node))
            self.in_scope(ctx, sym, body)
            return
        if t == "import_spec":
            path_node = node.child_by_field_name("path")
            name_node = node.child_by_field_name("name")
            spec = text(path_node).strip('"`')
            alias = text(name_node) if name_node is not None else spec.rsplit("/", 1)[-1]
            ctx.add_import(Import(spec, [], alias, node.start_point[0] + 1))
            return
        if t == "call_expression":
            func = node.child_by_field_name("function")
            if func is not None:
                if func.type == "identifier":
                    ctx.add_call(text(func), None, node)
                elif func.type == "selector_expression":
                    ctx.add_call(
                        text(func.child_by_field_name("field")),
                        text(func.child_by_field_name("operand")),
                        node,
                    )
        self.visit_children(node, ctx)

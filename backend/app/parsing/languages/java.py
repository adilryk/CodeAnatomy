"""Java extractor: classes/interfaces/enums/records, methods, constructors, imports, calls."""

from __future__ import annotations

from tree_sitter import Node

from app.parsing.languages.base import BaseExtractor, ExtractContext
from app.parsing.symbols import Import
from app.parsing.treesitter import first_line, text

_TYPES = ("class_declaration", "interface_declaration", "enum_declaration", "record_declaration")


def leading_block_comment(node: Node) -> str | None:
    prev = node.prev_sibling
    if prev is None or prev.type not in ("block_comment", "comment"):
        return None
    raw = text(prev)
    if not raw.startswith("/**") or node.start_point[0] - prev.end_point[0] > 1:
        return None
    lines = [ln.strip().lstrip("*").strip() for ln in raw[3:-2].splitlines()]
    return "\n".join(ln for ln in lines if ln and not ln.startswith("@")) or None


class JavaExtractor(BaseExtractor):
    language = "java"
    grammar = "java"

    def visit(self, node: Node, ctx: ExtractContext) -> None:
        t = node.type
        if t in _TYPES:
            name = text(node.child_by_field_name("name"))
            body = node.child_by_field_name("body")
            bases: list[str] = []
            sup = node.child_by_field_name("superclass")
            if sup is not None:
                bases += [text(c) for c in sup.named_children]
            header = ctx.source[node.start_byte : body.start_byte if body else node.end_byte]
            sym = ctx.add_symbol(
                node,
                name,
                "class",
                first_line(header.decode("utf-8", "replace")),
                leading_block_comment(node),
                bases,
            )
            self.in_scope(ctx, sym, body)
            return
        if t in ("method_declaration", "constructor_declaration"):
            name = text(node.child_by_field_name("name"))
            body = node.child_by_field_name("body")
            header = ctx.source[node.start_byte : body.start_byte if body else node.end_byte]
            sym = ctx.add_symbol(
                node,
                name,
                "method",
                first_line(header.decode("utf-8", "replace").rstrip(" ;{")),
                leading_block_comment(node),
            )
            self.in_scope(ctx, sym, body)
            return
        if t == "import_declaration":
            ids = [c for c in node.named_children if c.type in ("scoped_identifier", "identifier")]
            if ids:
                full = text(ids[0])
                wildcard = any(c.type == "asterisk" for c in node.named_children)
                if wildcard:
                    ctx.add_import(Import(full, ["*"], None, node.start_point[0] + 1))
                else:
                    ctx.add_import(
                        Import(full, [], full.rsplit(".", 1)[-1], node.start_point[0] + 1)
                    )
            return
        if t == "method_invocation":
            name = text(node.child_by_field_name("name"))
            obj = node.child_by_field_name("object")
            ctx.add_call(name, text(obj) if obj is not None else None, node)
        if t == "object_creation_expression":
            typ = node.child_by_field_name("type")
            if typ is not None:
                ctx.add_call(text(typ).split("<")[0], None, node)
        self.visit_children(node, ctx)

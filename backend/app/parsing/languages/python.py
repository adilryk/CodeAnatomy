"""Python extractor: modules, classes, functions, methods (async/decorated/nested),
docstrings, imports (incl. aliases and relative), call sites and base classes."""

from __future__ import annotations

import ast
import re

from tree_sitter import Node

from app.parsing.languages.base import BaseExtractor, ExtractContext
from app.parsing.symbols import Import, SymbolKind
from app.parsing.treesitter import first_line, text

_OVERLOAD = re.compile(r"^@\s*(?:[\w.]+\.)?overload\s*$")


def _string_value(node: Node) -> str | None:
    if node.type not in ("string", "docstring", "concatenated_string"):
        return None
    raw = text(node)
    try:
        value = ast.literal_eval(raw)  # literal parsing only, never evaluates code
    except (ValueError, SyntaxError):
        value = raw.strip("\"'rRbBuUfF")
    return value.strip() if isinstance(value, str) else None


def _docstring(body: Node | None) -> str | None:
    if body is None:
        return None
    for child in body.children:
        if child.type == "comment":
            continue
        if child.type == "docstring":
            return _string_value(child)
        if child.type == "expression_statement" and child.named_children:
            return _string_value(child.named_children[0])
        return None
    return None


def _callee(func: Node) -> tuple[str, str | None]:
    if func.type == "identifier":
        return text(func), None
    if func.type == "attribute":
        attr = func.child_by_field_name("attribute")
        obj = func.child_by_field_name("object")
        return text(attr), text(obj) if obj is not None else None
    return "", None


class PythonExtractor(BaseExtractor):
    language = "python"
    grammar = "python"

    def module_doc(self, root: Node) -> str | None:
        return _docstring(root)

    def visit(self, node: Node, ctx: ExtractContext) -> None:
        t = node.type
        if t == "decorated_definition":
            definition = node.child_by_field_name("definition")
            decorators = [c for c in node.children if c.type == "decorator"]
            if any(_OVERLOAD.search(text(d)) for d in decorators):
                return  # typing.overload stubs: the real implementation follows
            if definition is not None:
                # visit decorators (they may contain calls) then the def, keeping decorator lines
                for child in node.children:
                    if child.type == "decorator":
                        self.visit_children(child, ctx)
                self._definition(definition, ctx, range_node=node)
            return
        if t in ("function_definition", "class_definition"):
            self._definition(node, ctx, range_node=node)
            return
        if t == "import_statement":
            self._import(node, ctx)
            return
        if t == "import_from_statement":
            self._import_from(node, ctx)
            return
        if t == "call":
            func = node.child_by_field_name("function")
            if func is not None:
                callee, receiver = _callee(func)
                ctx.add_call(callee, receiver, node)
        if t == "lambda":
            return
        self.visit_children(node, ctx)

    def _definition(self, node: Node, ctx: ExtractContext, range_node: Node) -> None:
        name = text(node.child_by_field_name("name"))
        body = node.child_by_field_name("body")
        header = ctx.source[node.start_byte : body.start_byte if body else node.end_byte]
        header_text = "\n".join(
            line.split("  #")[0].split("# type:")[0]
            for line in header.decode("utf-8", "replace").split("\n")
        )
        signature = first_line(header_text.rstrip().rstrip(":"))
        if node.type == "class_definition":
            supers = node.child_by_field_name("superclasses")
            bases = []
            if supers is not None:
                for arg in supers.named_children:
                    if arg.type in ("identifier", "attribute"):
                        bases.append(text(arg))
            sym = ctx.add_symbol(
                node, name, "class", signature, _docstring(body), bases, range_node=range_node
            )
            # base-class expressions may contain calls (rare) – ignore
        else:
            kind: SymbolKind = "method" if ctx.current.kind == "class" else "function"
            sym = ctx.add_symbol(
                node, name, kind, signature, _docstring(body), range_node=range_node
            )
            # default values may contain calls: attribute them to the enclosing scope
            params = node.child_by_field_name("parameters")
            if params is not None:
                self.visit_children(params, ctx)
        self.in_scope(ctx, sym, body)

    def _import(self, node: Node, ctx: ExtractContext) -> None:
        line = node.start_point[0] + 1
        for child in node.named_children:
            if child.type == "dotted_name":
                mod = text(child)
                ctx.add_import(Import(module=mod, names=[], alias=None, line=line))
            elif child.type == "aliased_import":
                mod = text(child.child_by_field_name("name"))
                alias = text(child.child_by_field_name("alias"))
                ctx.add_import(Import(module=mod, names=[], alias=alias, line=line))

    def _import_from(self, node: Node, ctx: ExtractContext) -> None:
        line = node.start_point[0] + 1
        mod_node = node.child_by_field_name("module_name")
        level = 0
        module = ""
        if mod_node is not None:
            if mod_node.type == "relative_import":
                for c in mod_node.children:
                    if c.type == "import_prefix":
                        level = text(c).count(".")
                    elif c.type == "dotted_name":
                        module = text(c)
            else:
                module = text(mod_node)
        names: list[str] = []
        aliases: dict[str, str] = {}
        for child in node.children_by_field_name("name"):
            if child.type == "dotted_name":
                n = text(child)
                names.append(n)
                aliases[n] = n
            elif child.type == "aliased_import":
                n = text(child.child_by_field_name("name"))
                a = text(child.child_by_field_name("alias"))
                names.append(n)
                aliases[a] = n
        if any(c.type == "wildcard_import" for c in node.children):
            names.append("*")
        ctx.add_import(
            Import(module=module, names=names, alias=None, line=line, aliases=aliases, level=level)
        )

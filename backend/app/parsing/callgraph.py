"""Best-effort static call graph (name-based resolution with import tracking).

Resolution order for a call site (see tree-sitter-parsing skill):
1. local / nested definition in an enclosing scope
2. ``self.`` / ``this.`` → method on the enclosing class (walking base classes)
3. imported name / alias → symbol in the target module
4. same-module symbol (and star-imported modules)
5. unique global symbol name in the snapshot
6. otherwise unresolved: kept with ``callee=None`` – never dropped.
Also emits ``import`` and ``inherit`` edges.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Literal

from app.parsing.symbols import CallSite, ParsedFile, Symbol

SymbolKey = tuple[str, str]  # (path, qualified_name)
EdgeKind = Literal["call", "import", "inherit"]
SELF_NAMES = frozenset({"self", "this", "cls"})
SUPER_NAMES = frozenset({"super()", "super"})
_CTOR = re.compile(r"^(?:new\s+)?([A-Za-z_][\w.]*)\(.*\)$", re.S)


@dataclass(frozen=True)
class GraphEdge:
    caller: SymbolKey
    callee: SymbolKey | None
    callee_name: str
    kind: EdgeKind
    line: int


@dataclass
class _Binding:
    kind: Literal["module", "symbol"]
    target: str | SymbolKey


@dataclass
class CallGraph:
    edges: list[GraphEdge] = field(default_factory=list)

    @property
    def resolved_ratio(self) -> float:
        calls = [e for e in self.edges if e.kind == "call"]
        return sum(1 for e in calls if e.callee) / len(calls) if calls else 1.0


class _Index:
    def __init__(self, files: list[ParsedFile]) -> None:
        self.files = files
        self.symbols: dict[SymbolKey, Symbol] = {}
        self.by_qn: dict[str, list[SymbolKey]] = defaultdict(list)
        self.children: dict[str, dict[str, SymbolKey]] = defaultdict(dict)
        self.modules: dict[str, list[ParsedFile]] = defaultdict(list)
        self.global_names: dict[str, list[SymbolKey]] = defaultdict(list)
        self.class_bases: dict[str, list[str]] = {}
        for pf in files:
            self.modules[pf.module].append(pf)
            for s in pf.symbols:
                key = (pf.path, s.qualified_name)
                self.symbols[key] = s
                self.by_qn[s.qualified_name].append(key)
                if s.kind != "module":
                    if s.parent is not None:
                        self.children[s.parent].setdefault(s.name, key)
                    self.global_names[s.name].append(key)
        self.module_suffixes = sorted(self.modules)

    def module_key(self, module: str) -> SymbolKey | None:
        pfs = self.modules.get(module)
        return (pfs[0].path, module) if pfs else None

    def is_class(self, key: SymbolKey) -> bool:
        return self.symbols[key].kind == "class"

    # ---- modules -------------------------------------------------------------------
    def resolve_module(self, spec: str, pf: ParsedFile, level: int = 0) -> str | None:
        if level > 0:
            parts = pf.module.split(".")
            is_pkg = pf.path.endswith("__init__.py")
            base = parts if is_pkg else parts[:-1]
            if level > 1:
                base = base[: len(base) - (level - 1)]
            target = ".".join([*base, spec] if spec else base)
            return target if target in self.modules else None
        if not spec:
            return None
        if spec in self.modules:
            return spec
        candidates: list[str] = []
        dotted = spec.replace("/", ".")
        attempts = [dotted]
        if "/" in spec:  # Go-style import path: drop host/org prefixes progressively
            segs = dotted.split(".")
            attempts += [".".join(segs[i:]) for i in range(1, len(segs))]
        for attempt in attempts:
            if attempt in self.modules:
                return attempt
            candidates = [m for m in self.modules if m.endswith("." + attempt)]
            if candidates:
                return min(candidates, key=len)
        return None

    def member_of_module(self, module: str, name: str) -> SymbolKey | None:
        key = self.children.get(module, {}).get(name)
        if key is not None:
            return key
        # Java-style: module "pkg.Repo" contains class "Repo" holding the members
        cls = self.children.get(module, {}).get(module.rsplit(".", 1)[-1])
        if cls is not None:
            return self.children.get(cls[1], {}).get(name)
        return None

    # ---- classes -------------------------------------------------------------------
    def method_on_class(
        self, class_qn: str, name: str, seen: set[str] | None = None
    ) -> SymbolKey | None:
        seen = seen or set()
        if class_qn in seen:
            return None
        seen.add(class_qn)
        key = self.children.get(class_qn, {}).get(name)
        if key is not None:
            return key
        for base in self.class_bases.get(class_qn, []):
            found = self.method_on_class(base, name, seen)
            if found:
                return found
        return None


class CallGraphBuilder:
    def __init__(self, files: list[ParsedFile]) -> None:
        self.idx = _Index(files)
        self.bindings: dict[str, dict[str, _Binding]] = {}
        self.star: dict[str, list[str]] = {}

    def build(self) -> CallGraph:
        graph = CallGraph()
        for pf in self.idx.files:
            graph.edges.extend(self._import_edges(pf))
        for pf in self.idx.files:
            graph.edges.extend(self._inherit_edges(pf))
        for pf in self.idx.files:
            for call in pf.calls:
                graph.edges.append(self._call_edge(pf, call))
        return graph

    # ---- imports -------------------------------------------------------------------
    def _import_edges(self, pf: ParsedFile) -> list[GraphEdge]:
        table: dict[str, _Binding] = {}
        stars: list[str] = []
        edges: list[GraphEdge] = []
        mod_key = (pf.path, pf.module)
        for imp in pf.imports:
            target = self.idx.resolve_module(imp.module, pf, imp.level)
            raw = ("." * imp.level) + imp.module
            edges.append(
                GraphEdge(
                    mod_key,
                    self.idx.module_key(target) if target else None,
                    raw,
                    "import",
                    imp.line,
                )
            )
            if target is None:
                continue
            if not imp.names or imp.alias:
                if imp.alias:
                    table[imp.alias] = _Binding("module", target)
                table[imp.module] = _Binding("module", target)
                top = imp.module.split(".")[0]
                if pf.language == "python" and top not in table and not imp.alias:
                    top_mod = self.idx.resolve_module(top, pf)
                    if top_mod:
                        table[top] = _Binding("module", top_mod)
            for name in imp.names:
                if name == "*":
                    stars.append(target)
            for local, orig in (imp.aliases or {n: n for n in imp.names if n != "*"}).items():
                sym = self._resolve_imported(target, orig, local)
                if sym is not None:
                    table[local] = sym
        self.bindings[pf.path] = table
        self.star[pf.path] = stars
        return edges

    def _resolve_imported(self, module: str, orig: str, local: str) -> _Binding | None:
        if orig == "default":
            key = self.idx.member_of_module(module, local)
            if key is None:
                tops = [
                    k
                    for k in self.idx.children.get(module, {}).values()
                    if self.idx.symbols[k].kind in ("class", "function")
                ]
                key = tops[0] if len(tops) == 1 else None
            return _Binding("symbol", key) if key else None
        key = self.idx.member_of_module(module, orig)
        if key is not None:
            return _Binding("symbol", key)
        sub = f"{module}.{orig}"
        if sub in self.idx.modules:
            return _Binding("module", sub)
        return None

    # ---- inheritance ---------------------------------------------------------------
    def _inherit_edges(self, pf: ParsedFile) -> list[GraphEdge]:
        edges = []
        for s in pf.symbols:
            if s.kind != "class":
                continue
            resolved: list[str] = []
            for base in s.bases:
                receiver, _, name = base.rpartition(".")
                key = self._resolve(pf, s.qualified_name, name, receiver or None, classes_only=True)
                edges.append(
                    GraphEdge((pf.path, s.qualified_name), key, base, "inherit", s.start_line)
                )
                if key is not None:
                    resolved.append(key[1])
            self.idx.class_bases[s.qualified_name] = resolved
        return edges

    # ---- calls ---------------------------------------------------------------------
    def _call_edge(self, pf: ParsedFile, call: CallSite) -> GraphEdge:
        key = self._resolve(pf, call.caller_qualified_name, call.callee_name, call.receiver)
        return GraphEdge((pf.path, call.caller_qualified_name), key, call.raw, "call", call.line)

    def _scope_chain(self, pf: ParsedFile, qn: str) -> list[str]:
        chain = []
        cur: str | None = qn
        while cur:
            key = (pf.path, cur)
            sym = self.idx.symbols.get(key)
            if sym is None:
                break
            # Python: class bodies don't form an enclosing scope for functions
            if not (pf.language == "python" and sym.kind == "class" and cur != qn):
                chain.append(cur)
            cur = sym.parent
        if pf.module not in chain:
            chain.append(pf.module)
        return chain

    def _enclosing_class(self, pf: ParsedFile, qn: str) -> str | None:
        cur: str | None = qn
        while cur:
            sym = self.idx.symbols.get((pf.path, cur))
            if sym is None:
                # Go / C++ out-of-class methods: parent class may live in another file
                keys = self.idx.by_qn.get(cur)
                if keys and self.idx.symbols[keys[0]].kind == "class":
                    return cur
                return None
            if sym.kind == "class":
                return cur
            cur = sym.parent
        return None

    def _lookup_unqualified(
        self, pf: ParsedFile, caller: str, name: str, classes_only: bool
    ) -> SymbolKey | None:
        def ok(k: SymbolKey | None) -> bool:
            return k is not None and (not classes_only or self.idx.is_class(k))

        # 1. local / nested definitions in enclosing scopes (incl. same module = step 4)
        for scope in self._scope_chain(pf, caller):
            k = self.idx.children.get(scope, {}).get(name)
            if ok(k):
                return k
        # implicit `this` (Java / C++ / TS methods calling siblings without `this.`)
        implicit_this = pf.language in ("java", "cpp")
        if implicit_this:
            cls = self._enclosing_class(pf, caller)
            if cls:
                k = self.idx.method_on_class(cls, name)
                if ok(k):
                    return k
        # 3. imported names
        b = self.bindings.get(pf.path, {}).get(name)
        if b is not None and b.kind == "symbol":
            target = b.target
            if isinstance(target, tuple) and ok(target):
                return target
        # 4b. star imports / includes
        for mod in self.star.get(pf.path, []):
            k = self.idx.member_of_module(mod, name)
            if ok(k):
                return k
        # 5. unique global name (bare calls only reach methods in implicit-`this` languages)
        cands = [
            k
            for k in self.idx.global_names.get(name, [])
            if ok(k) and (implicit_this or self.idx.symbols[k].kind != "method")
        ]
        if len(cands) == 1:
            return cands[0]
        return None

    def _resolve(
        self,
        pf: ParsedFile,
        caller: str,
        name: str,
        receiver: str | None,
        classes_only: bool = False,
    ) -> SymbolKey | None:
        if receiver is None:
            return self._lookup_unqualified(pf, caller, name, classes_only)
        # 2. self / this / super
        if receiver in SELF_NAMES or receiver in SUPER_NAMES:
            cls = self._enclosing_class(pf, caller)
            if cls is None:
                return None
            if receiver in SUPER_NAMES:
                for base in self.idx.class_bases.get(cls, []):
                    k = self.idx.method_on_class(base, name)
                    if k:
                        return k
                return None
            return self.idx.method_on_class(cls, name)
        # `Foo().bar()` / `new Foo().bar()`: method on the constructed class
        ctor = _CTOR.match(receiver)
        if ctor:
            cls_name = ctor.group(1).split(".")[-1]
            cls_key = self._lookup_unqualified(pf, caller, cls_name, classes_only=True)
            if cls_key is not None:
                return self.idx.method_on_class(cls_key[1], name)
        bindings = self.bindings.get(pf.path, {})
        # 3. receiver is an imported module or class
        b = bindings.get(receiver)
        if b is not None:
            if b.kind == "module":
                return self.idx.member_of_module(str(b.target), name)
            target: SymbolKey = b.target  # type: ignore[assignment]
            if self.idx.is_class(target):
                return self.idx.method_on_class(target[1], name)
        # receiver names a class visible from here (static call / Class::method)
        if receiver.replace("::", ".").split(".")[-1][:1].isupper():
            cls_key = self._lookup_unqualified(
                pf, caller, receiver.replace("::", ".").split(".")[-1], classes_only=True
            )
            if cls_key is not None:
                k = self.idx.method_on_class(cls_key[1], name)
                if k:
                    return k
        if classes_only:
            return None
        # 5. unique global method/function name (receiver type unknown)
        if len(name) >= 3:
            cands = [
                k
                for k in self.idx.global_names.get(name, [])
                if self.idx.symbols[k].kind in ("method", "function")
            ]
            if len(cands) == 1:
                return cands[0]
        return None


def build_call_graph(files: list[ParsedFile]) -> CallGraph:
    return CallGraphBuilder(files).build()

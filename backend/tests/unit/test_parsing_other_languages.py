from app.parsing.languages import extractor_for

TS = b"""import express, { Router as R } from "express";
import * as utils from "./utils";
const db = require("../db");
/** Auth. */
export class AuthService extends BaseService {
  /** Log in. */
  async login(user: string): Promise<void> {
    this.verify(user);
    utils.hash(user);
  }
  static make = () => new AuthService();
}
export const arrow = async (x: number) => helper(x);
function broken( {
"""


def test_typescript():
    pf = extractor_for("typescript").extract(TS, "src/auth/service.ts")
    by = {s.qualified_name: s for s in pf.symbols}
    cls = by["src.auth.service.AuthService"]
    assert cls.kind == "class" and cls.bases == ["BaseService"] and cls.docstring == "Auth."
    login = by["src.auth.service.AuthService.login"]
    assert login.kind == "method" and login.docstring == "Log in."
    assert login.signature == "async login(user: string): Promise<void>"
    assert by["src.auth.service.AuthService.make"].kind == "method"
    assert by["src.auth.service.arrow"].kind == "function"
    imports = {i.module: i for i in pf.imports}
    assert imports["express"].aliases == {"express": "default", "R": "Router"}
    assert imports["src.auth.utils"].alias == "utils"
    assert imports["src.db"].alias == "db"
    calls = {(c.caller_qualified_name.rsplit(".", 1)[-1], c.raw) for c in pf.calls}
    assert ("login", "this.verify") in calls and ("login", "utils.hash") in calls
    assert ("make", "AuthService") in calls and ("arrow", "helper") in calls
    assert pf.parse_errors >= 1


def test_javascript_tsx_parse():
    pf = extractor_for("tsx").extract(
        b"export default function App() { return <div onClick={() => go()} />; }\n", "src/App.tsx"
    )
    assert [s.name for s in pf.symbols if s.kind == "function"] == ["App"]
    assert any(c.callee_name == "go" for c in pf.calls)
    js = extractor_for("javascript").extract(b"class A extends B { m() { return 1 } }\n", "a.js")
    assert [s.bases for s in js.symbols if s.kind == "class"] == [["B"]]


def test_java():
    src = b"""package a;
import com.x.Repo;
/** Doc. */
public class S extends Base {
  public int f() { return g() + Repo.h(); }
  S() { new Thing(); }
  static class In { void x() {} }
}
"""
    pf = extractor_for("java").extract(src, "src/a/S.java")
    by = {s.qualified_name: s for s in pf.symbols}
    assert by["src.a.S.S"].kind == "class" and by["src.a.S.S"].docstring == "Doc."
    assert by["src.a.S.S.f"].kind == "method" and by["src.a.S.S.In.x"].kind == "method"
    assert pf.imports[0].alias == "Repo"
    assert {c.raw for c in pf.calls} >= {"g", "Repo.h", "Thing"}


def test_go():
    src = b"""package store
import (
  "fmt"
  db "example.com/app/db"
)
// Store doc.
type Store struct{}
// Get doc.
func (s *Store) Get() string { fmt.Println(); return s.lookup() }
func New() *Store { return db.Open() }
"""
    pf = extractor_for("go").extract(src, "app/store/store.go")
    by = {s.qualified_name: s for s in pf.symbols}
    assert by["app.store.Store"].kind == "class" and by["app.store.Store"].docstring == "Store doc."
    assert (
        by["app.store.Store.Get"].kind == "method"
        and by["app.store.Store.Get"].docstring == "Get doc."
    )
    assert by["app.store.New"].kind == "function"
    assert {i.alias for i in pf.imports} == {"fmt", "db"}
    assert "self.lookup" in {c.raw for c in pf.calls}  # receiver var normalised


def test_c_and_cpp():
    c = extractor_for("c").extract(b'#include "u.h"\nint add(int a){ return inc(a); }\n', "lib/m.c")
    assert [s.qualified_name for s in c.symbols] == ["lib.m", "lib.m.add"]
    assert c.imports[0].module == "lib.u"
    cpp = extractor_for("cpp").extract(
        b"class S : public B { int f() { return g(); } };\nint S::h() { return f(); }\n", "s.cpp"
    )
    by = {s.qualified_name: s for s in cpp.symbols}
    assert (
        by["s.S"].bases == ["B"] and by["s.S.f"].kind == "method" and by["s.S.h"].kind == "method"
    )


def test_go_root_files_share_package_module():
    from app.parsing.callgraph import build_call_graph

    a = extractor_for("go").extract(
        b"package mux\nfunc (r *Router) Match() bool { return r.match() }\n", "mux.go"
    )
    b = extractor_for("go").extract(
        b"package mux\ntype Router struct{}\nfunc (r *Router) match() bool { return true }\n",
        "route.go",
    )
    assert a.module == b.module == "mux"
    edges = {
        (e.caller[1], e.callee[1] if e.callee else None) for e in build_call_graph([a, b]).edges
    }
    assert ("mux.Router.Match", "mux.Router.match") in edges

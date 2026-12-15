import json

import pytest

from app.ingestion.extract import load_directory
from app.parsing import parse_source_files
from app.parsing.callgraph import build_call_graph
from app.security.limits import IngestLimits
from tests.conftest import FIXTURES, REPOS
from tests.fixtures.gen_expected import snapshot


@pytest.mark.parametrize("repo", ["flask_app", "ts_express", "mixed"])
def test_matches_golden_files(repo):
    symbols, edges = snapshot(REPOS / repo)
    expected = FIXTURES / "expected" / repo
    assert symbols == json.loads((expected / "expected_symbols.json").read_text())
    assert edges == json.loads((expected / "expected_edges.json").read_text())


def _graph(repo):
    parsed = parse_source_files(load_directory(str(REPOS / repo), IngestLimits()).files)
    return {
        (e.kind, e.caller[1], e.callee[1] if e.callee else None, e.callee_name)
        for e in build_call_graph(parsed).edges
    }


def test_python_resolution_rules():
    g = _graph("flask_app")
    svc = "app.services.AuthService"
    assert (
        "call",
        f"{svc}.login",
        "app.db.UserRepo.find_user",
        "self.repo.find_user",
    ) in g  # unique
    assert ("call", f"{svc}.login", "app.base.BaseService.log", "self.log") in g  # inherited method
    assert ("call", f"{svc}.login", "app.security.verify_password", "check_pw") in g  # import alias
    assert ("call", f"{svc}.login", f"{svc}._issue_token", "self._issue_token") in g
    assert ("call", f"{svc}.__init__", "app.base.BaseService.__init__", "super().__init__") in g
    assert ("call", "app.auth.register_routes.login", f"{svc}.login", "AuthService().login") in g
    assert ("inherit", svc, "app.base.BaseService", "BaseService") in g
    assert ("import", "app.services", "app.security", ".security") in g
    # unresolved calls are kept, never dropped
    assert ("call", f"{svc}._issue_token", None, "secrets.token_hex") in g


def test_typescript_resolution_rules():
    g = _graph("ts_express")
    ctl = "src.controllers.auth.AuthController"
    assert ("call", f"{ctl}.login", "src.services.users.findUser", "findUser") in g
    assert ("call", f"{ctl}.login", "src.lib.jwt.signToken", "jwt.signToken") in g
    assert ("call", f"{ctl}.login", f"{ctl}.fail", "this.fail") in g
    assert (
        "call",
        "src.services.users.checkPassword",
        "src.services.users.hashPassword",
        "hashPassword",
    ) in g


def test_go_java_c_resolution():
    g = _graph("mixed")
    assert ("call", "goapp.main", "goapp.store.New", "store.New") in g
    assert ("call", "goapp.store.Store.Get", "goapp.store.Store.lookup", "self.lookup") in g
    assert (
        "call",
        "java.com.demo.Greeter.Greeter.greet",
        "java.com.demo.Greeter.Greeter.prefix",
        "prefix",
    ) in g
    assert ("call", "native.math.twice", "native.math.add", "add") in g

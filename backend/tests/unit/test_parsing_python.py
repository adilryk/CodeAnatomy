from app.parsing.languages.python import PythonExtractor

SRC = b'''"""Module doc."""
import os, json as j
from .models import User as U
from ..core import db

@decorator(arg())
def login(name):
    """Log in."""
    return verify(U.find(name))

class Service(Base, mixins.Logged):
    """Svc."""
    async def run(self):
        def inner():
            pass
        inner()
        await self.save(1)

    @staticmethod
    def helper():
        lam = lambda x: x
        return lam

def broken(:
    pass
'''


def _parse():
    return PythonExtractor().extract(SRC, "pkg/auth.py")


def test_symbols_kinds_and_ranges():
    pf = _parse()
    by = {s.qualified_name: s for s in pf.symbols}
    assert by["pkg.auth"].kind == "module" and by["pkg.auth"].docstring == "Module doc."
    login = by["pkg.auth.login"]
    assert (login.kind, login.start_line, login.end_line) == (
        "function",
        6,
        9,
    )  # decorator included
    assert login.docstring == "Log in."
    assert by["pkg.auth.Service"].bases == ["Base", "mixins.Logged"]
    run = by["pkg.auth.Service.run"]
    assert run.kind == "method" and run.signature.startswith("async def run")
    assert by["pkg.auth.Service.run.inner"].kind == "function"  # nested
    assert by["pkg.auth.Service.helper"].kind == "method"  # decorated static
    assert "pkg.auth.broken" in by  # syntax-error file keeps partial symbols
    assert pf.parse_errors >= 1
    for s in pf.symbols:
        assert 1 <= s.start_line <= s.end_line <= pf.loc


def test_imports_aliases_relative():
    imports = _parse().imports
    assert [(i.module, i.alias) for i in imports[:2]] == [("os", None), ("json", "j")]
    rel = imports[2]
    assert (rel.module, rel.level, rel.aliases) == ("models", 1, {"U": "User"})
    assert (imports[3].module, imports[3].level) == ("core", 2)


def test_calls_attributed_to_scopes():
    calls = {(c.caller_qualified_name, c.raw) for c in _parse().calls}
    assert ("pkg.auth", "decorator") in calls and ("pkg.auth", "arg") in calls
    assert ("pkg.auth.login", "U.find") in calls
    assert ("pkg.auth.Service.run", "inner") in calls
    assert ("pkg.auth.Service.run", "self.save") in calls


def test_overload_stubs_skipped_and_signature_comments_stripped():
    src = b"""import typing as t
class S:
    @t.overload
    def unsign(self, v: str) -> str: ...
    @typing.overload
    def unsign(self, v: bytes) -> bytes: ...
    def unsign(  # type: ignore[overload-overlap]
        self, v,  # the value
    ):
        return v
"""
    pf = PythonExtractor().extract(src, "m.py")
    unsigns = [s for s in pf.symbols if s.name == "unsign"]
    assert len(unsigns) == 1 and unsigns[0].start_line == 7
    assert unsigns[0].signature == "def unsign( self, v, )"

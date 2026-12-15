import io
import tarfile

import pytest

from app.ingestion.extract import UnsafeArchiveError, load_directory, safe_extract
from app.ingestion.filters import is_binary, is_ignored_path, language_for, looks_generated
from app.security.limits import IngestLimits


def _tar(members: list[tuple[str, bytes | None, str]]) -> io.BytesIO:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data, kind in members:
            info = tarfile.TarInfo(name)
            if kind == "file":
                info.size = len(data or b"")
                tar.addfile(info, io.BytesIO(data or b""))
            elif kind == "sym":
                info.type = tarfile.SYMTYPE
                info.linkname = "/etc/passwd"
                tar.addfile(info)
            elif kind == "dev":
                info.type = tarfile.CHRTYPE
                tar.addfile(info)
    buf.seek(0)
    return buf


def _run(buf: io.BytesIO, **kw):
    size = len(buf.getvalue())
    return safe_extract(buf, size, IngestLimits(**kw))


def test_extracts_and_strips_top_dir():
    rep = _run(
        _tar(
            [
                ("o-r-sha/app/main.py", b"print(1)\n", "file"),
                ("o-r-sha/node_modules/x.js", b"x", "file"),
                ("o-r-sha/img.png", b"\x89PNG", "file"),
                ("o-r-sha/package-lock.json", b"{}", "file"),
            ]
        )
    )
    assert [f.path for f in rep.files] == ["app/main.py"]
    assert rep.files[0].language == "python"
    assert rep.skipped_ignored == 3


@pytest.mark.parametrize("name", ["o-r/../../etc/passwd", "/abs/path.py", "o/..\\..\\x.py"])
def test_rejects_traversal(name):
    with pytest.raises(UnsafeArchiveError):
        _run(_tar([(name, b"x", "file")]))


def test_skips_symlinks_and_rejects_devices():
    rep = _run(_tar([("o-r/link.py", None, "sym"), ("o-r/a.py", b"x=1\n", "file")]))
    assert rep.skipped_links == 1 and len(rep.files) == 1
    with pytest.raises(UnsafeArchiveError):
        _run(_tar([("o-r/dev", None, "dev")]))


def test_zip_bomb_guard():
    big = b"a = 1\n" * 200_000  # ~1.2 MB, compresses extremely well
    with pytest.raises(UnsafeArchiveError, match="zip-bomb"):
        _run(_tar([("o-r/a.py", big, "file")]), max_file_bytes=5_000_000)


def test_file_caps():
    rep = _run(
        _tar(
            [(f"o-r/f{i}.py", b"x=1\n", "file") for i in range(5)]
            + [("o-r/big.py", b"#" * 2000, "file")]
        ),
        max_files=3,
        max_file_bytes=1000,
    )
    assert len(rep.files) == 3 and rep.truncated and rep.skipped_large == 1


def test_not_a_tar():
    with pytest.raises(UnsafeArchiveError):
        _run(io.BytesIO(b"definitely not a tarball"))


def test_filters():
    assert is_ignored_path("a/node_modules/b.js") and is_ignored_path("x/.env")
    assert not is_ignored_path(".env.example")
    assert is_ignored_path("dist/app.min.js") and is_ignored_path("yarn.lock")
    assert not is_ignored_path("src/app.ts")
    assert language_for("Dockerfile") == "dockerfile" and language_for("a.tsx") == "tsx"
    assert is_binary(b"abc\x00def") and not is_binary("héllo".encode())
    assert looks_generated("x" * 6000) and not looks_generated("def f():\n    return 1\n")


def test_load_directory(repos_dir, tmp_path):
    rep = load_directory(str(repos_dir / "flask_app"), IngestLimits())
    assert "app/services.py" in {f.path for f in rep.files}
    (tmp_path / "real.py").write_text("x = 1\n")
    (tmp_path / "link.py").symlink_to(tmp_path / "real.py")
    rep = load_directory(str(tmp_path), IngestLimits())
    assert [f.path for f in rep.files] == ["real.py"] and rep.skipped_links == 1

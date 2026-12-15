"""File filters: ignore lists, binary detection, minified/generated detection, language map."""

from __future__ import annotations

from pathlib import PurePosixPath

IGNORED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "bower_components",
        "dist",
        "build",
        "out",
        "target",
        "vendor",
        "vendors",
        "third_party",
        "third-party",
        "external",
        "__pycache__",
        ".venv",
        "venv",
        "env",
        ".tox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".next",
        ".nuxt",
        ".turbo",
        "coverage",
        "htmlcov",
        "site-packages",
        "Pods",
        ".gradle",
        ".idea",
        ".vscode",
        "bin",
        "obj",
        ".terraform",
        ".cache",
    }
)
LOCKFILES = frozenset(
    {
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "poetry.lock",
        "Pipfile.lock",
        "uv.lock",
        "Cargo.lock",
        "Gemfile.lock",
        "composer.lock",
        "go.sum",
        "bun.lockb",
        "npm-shrinkwrap.json",
        "pdm.lock",
    }
)
BINARY_EXT = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".bmp",
        ".ico",
        ".webp",
        ".svg",
        ".pdf",
        ".zip",
        ".gz",
        ".tgz",
        ".bz2",
        ".xz",
        ".7z",
        ".rar",
        ".jar",
        ".war",
        ".class",
        ".so",
        ".dll",
        ".dylib",
        ".exe",
        ".bin",
        ".o",
        ".a",
        ".pyc",
        ".pyo",
        ".whl",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
        ".mp3",
        ".mp4",
        ".wav",
        ".ogg",
        ".mov",
        ".avi",
        ".webm",
        ".psd",
        ".sqlite",
        ".db",
        ".parquet",
        ".npy",
        ".npz",
        ".pkl",
        ".h5",
        ".onnx",
        ".pt",
        ".ckpt",
        ".ipynb",
        ".map",
        ".lock",
    }
)

CODE_LANGUAGES: dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".tsx": "tsx",
    ".java": "java",
    ".go": "go",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".hxx": "cpp",
}
TEXT_LANGUAGES: dict[str, str] = {
    ".md": "markdown",
    ".rst": "markdown",
    ".txt": "text",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".ini": "ini",
    ".cfg": "ini",
    ".html": "html",
    ".css": "css",
    ".scss": "css",
    ".sh": "shell",
    ".bash": "shell",
    ".sql": "sql",
    ".xml": "xml",
    ".gradle": "gradle",
    ".rb": "ruby",
    ".rs": "rust",
    ".php": "php",
    ".kt": "kotlin",
    ".swift": "swift",
    ".cs": "csharp",
    ".vue": "vue",
    ".svelte": "svelte",
}
SPECIAL_FILES: dict[str, str] = {
    "Dockerfile": "dockerfile",
    "Makefile": "makefile",
    "README": "markdown",
    "LICENSE": "text",
    "Procfile": "text",
    ".env.example": "ini",
}
SUPPORTED_CODE = sorted(set(CODE_LANGUAGES.values()))


def language_for(path: str) -> str | None:
    p = PurePosixPath(path)
    if p.name in SPECIAL_FILES:
        return SPECIAL_FILES[p.name]
    suffix = p.suffix.lower()
    return CODE_LANGUAGES.get(suffix) or TEXT_LANGUAGES.get(suffix)


def is_code_language(language: str | None) -> bool:
    return language in CODE_LANGUAGES.values()


def is_ignored_path(path: str) -> bool:
    p = PurePosixPath(path)
    if any(part in IGNORED_DIRS for part in p.parts[:-1]):
        return True
    name = p.name
    if name in LOCKFILES:
        return True
    if name.startswith(".env") and name != ".env.example":
        return True  # never ingest real env files
    if p.suffix.lower() in BINARY_EXT:
        return True
    lowered = name.lower()
    if lowered.endswith((".min.js", ".min.css", ".bundle.js", "-min.js")):
        return True
    return language_for(path) is None


def is_binary(data: bytes) -> bool:
    head = data[:8192]
    if b"\x00" in head:
        return True
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as exc:
        # tolerate a multi-byte char cut at the 8 KiB boundary
        return exc.start < len(head) - 4
    return False


def looks_generated(text: str) -> bool:
    """Minified / generated heuristic: very long lines."""
    lines = text.split("\n")
    if not lines:
        return False
    longest = max(len(line) for line in lines)
    avg = len(text) / max(1, len(lines))
    head = text[:500].lower()
    return longest > 5_000 or avg > 300 or "@generated" in head or "do not edit" in head

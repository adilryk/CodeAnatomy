"""Language extractor registry."""

from __future__ import annotations

from app.parsing.languages.base import BaseExtractor
from app.parsing.languages.c_cpp import CExtractor
from app.parsing.languages.golang import GoExtractor
from app.parsing.languages.java import JavaExtractor
from app.parsing.languages.javascript import JavaScriptExtractor
from app.parsing.languages.python import PythonExtractor


def extractor_for(language: str) -> BaseExtractor | None:
    match language:
        case "python":
            return PythonExtractor()
        case "javascript" | "typescript" | "tsx":
            return JavaScriptExtractor(language)
        case "java":
            return JavaExtractor()
        case "go":
            return GoExtractor()
        case "c" | "cpp":
            return CExtractor(language)
    return None

from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
REPOS = FIXTURES / "repos"


@pytest.fixture
def repos_dir() -> Path:
    return REPOS

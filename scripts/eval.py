"""Thin wrapper so `make eval` can run `uv run python ../scripts/eval.py` from backend/."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from tests.eval.run_eval import main  # noqa: E402

if __name__ == "__main__":
    main()

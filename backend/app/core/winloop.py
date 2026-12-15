"""Windows support: psycopg's async driver can't run on the default ProactorEventLoop.

* uvicorn:  ``uvicorn app.main:app --loop app.core.winloop:selector_loop``
* scripts / alembic / arq: call ``use_selector_loop_on_windows()`` before the loop starts.
Both are no-ops on Linux/macOS.
"""

from __future__ import annotations

import asyncio
import sys


def selector_loop() -> asyncio.AbstractEventLoop:
    """Loop factory for uvicorn's ``--loop`` option."""
    return asyncio.SelectorEventLoop()


def use_selector_loop_on_windows() -> None:
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())  # type: ignore[attr-defined,unused-ignore]

"""Anki-compatible CSV export: front,back,tags — UTF-8 with BOM, RFC 4180 escaping."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass

from app.security.redact import redact_text


@dataclass
class Card:
    front: str
    back: str
    tags: list[str]


def _tag(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_:\-]+", "_", s).strip("_")[:60]


def render_anki_csv(cards: list[Card]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow(["front", "back", "tags"])
    for c in cards:
        writer.writerow(
            [
                redact_text(c.front),
                redact_text(c.back).replace("\n", "<br>"),
                " ".join(_tag(t) for t in c.tags if t),
            ]
        )
    return "﻿" + buf.getvalue()

"""Small shared helpers."""

from __future__ import annotations

import re
import unicodedata
from datetime import date as date_cls


def slugify(value: str, fallback: str = "item") -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = value.encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return value or fallback


def parse_date(value: str | None) -> date_cls:
    if not value:
        return date_cls.today()
    return date_cls.fromisoformat(value)

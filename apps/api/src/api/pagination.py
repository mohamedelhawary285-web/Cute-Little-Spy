"""Keyset pagination for the foundation list routes (spec 001 contract §1).

`{"items": [...], "next_cursor": "..."}`; `limit` <= 200, default 50; the
cursor is an opaque base64 of (sort key, id). Opaque to the client, but never
trusted by the server: a cursor that does not decode to exactly that pair is
the caller's `validation_failed`, not a 500.
"""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

__all__ = [
    "DEFAULT_LIMIT",
    "MAX_LIMIT",
    "decode_cursor",
    "encode_cursor",
    "iso_z",
    "page",
]

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


def encode_cursor(sort_key: str, row_id: UUID) -> str:
    raw = json.dumps([sort_key, str(row_id)], separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def decode_cursor(cursor: str) -> tuple[str, UUID] | None:
    """The (sort key, id) pair, or None when the cursor is not one of ours."""
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii"))
        key, row_id = json.loads(raw.decode("utf-8"))
        if not isinstance(key, str):
            return None
        return key, UUID(row_id)
    except (ValueError, TypeError, UnicodeError):
        return None


def iso_z(value: datetime | None) -> str | None:
    """ISO-8601 with an explicit `Z` (contract §1 "Time")."""
    if value is None:
        return None
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def page(items: list[dict[str, Any]], limit: int, key: str) -> dict[str, Any]:
    """Trim a `limit + 1` fetch to `limit` and derive the next cursor from it."""
    more = len(items) > limit
    items = items[:limit]
    next_cursor = None
    if more and items:
        last = items[-1]
        next_cursor = encode_cursor(str(last[key]), last["id"])
    return {"items": items, "next_cursor": next_cursor}

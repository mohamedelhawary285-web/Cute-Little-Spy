"""Cursor pagination (spec 001 contracts/http-api.md §1).

Every list answers `{"items": [...], "next_cursor": "..."}`, with `limit` at
most 200 (default 50) and `next_cursor` null on the last page. The cursor is
an opaque base64 of (sort key, id): keyset paging, so a page neither skips nor
repeats a row when rows are added or removed between requests, and no client
can compute a cursor it was not given -- nor would it gain anything, since the
query behind it is still the caller's own tenant under RLS.

A cursor that does not decode is `validation_failed` on the `cursor` field.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Generic, TypeVar
from uuid import UUID

from fastapi import Query, Request
from pydantic import BaseModel

from api.problems import problem

__all__ = ["Cursor", "Limit", "Page", "decode_cursor", "encode_cursor", "page_of"]

T = TypeVar("T")

DEFAULT_LIMIT = 50
MAX_LIMIT = 200

Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT)]
Cursor = Annotated[str | None, Query(max_length=512)]


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    return value


def encode_cursor(key: Any, row_id: Any) -> str:
    raw = json.dumps([_plain(key), _plain(row_id)], separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(
    request: Request,
    cursor: str,
    key: Callable[[Any], Any] = datetime.fromisoformat,
    row_id: Callable[[Any], Any] = UUID,
) -> tuple[Any, Any]:
    """The (sort key, id) a cursor carries, parsed, or `validation_failed`."""
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        k, i = json.loads(raw)
        return key(k), row_id(i)
    except (ValueError, TypeError, json.JSONDecodeError):
        raise problem(
            request,
            "validation_failed",
            errors=[{"field": "cursor", "code": "invalid_cursor"}],
        ) from None


def page_of(
    rows: list[Any],
    limit: int,
    key: Callable[[Any], Any],
    row_id: Callable[[Any], Any],
) -> tuple[list[Any], str | None]:
    """Split `limit + 1` fetched rows into the page and the next cursor."""
    if len(rows) <= limit:
        return rows, None
    last = rows[limit - 1]
    return rows[:limit], encode_cursor(key(last), row_id(last))

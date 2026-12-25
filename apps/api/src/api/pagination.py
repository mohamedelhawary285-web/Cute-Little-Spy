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
from datetime import UTC, date, datetime
from typing import Annotated, Any, Generic, TypeVar
from uuid import UUID

from fastapi import Query, Request
from pydantic import BaseModel

from api.problems import problem

__all__ = [
    "DEFAULT_LIMIT",
    "MAX_LIMIT",
    "Cursor",
    "Limit",
    "Page",
    "day_and_time",
    "decode_cursor",
    "encode_cursor",
    "iso_z",
    "page",
    "page_of",
    "parse_cursor",
    "plain_text",
    "start_after",
]

T = TypeVar("T")

DEFAULT_LIMIT = 50
MAX_LIMIT = 200

Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT)]
Cursor = Annotated[str | None, Query(max_length=512)]


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None


def _plain(value: Any) -> Any:
    # date before datetime is not needed: datetime is a date, and isoformat is
    # the same call -- but a bare date (a price's effective_from) is not a
    # datetime and json cannot encode it at all.
    if isinstance(value, (datetime, date)):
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


def start_after(
    request: Request,
    cursor: str | None,
    key: Callable[[Any], Any] = datetime.fromisoformat,
) -> tuple[Any, Any]:
    """`decode_cursor`, or a pair of nulls for the first page: the two binds of
    a query whose keyset predicate begins `$n is null or ...`."""
    return (None, None) if cursor is None else decode_cursor(request, cursor, key=key)


def plain_text(value: Any) -> str:
    """The sort key of a list ordered by name.

    A NUL cannot be sent to Postgres as text: without this check a made-up
    cursor would answer 500 instead of `validation_failed`."""
    if not isinstance(value, str) or "\x00" in value:
        raise ValueError("not a text sort key")
    return value


def day_and_time(value: Any) -> tuple[date, datetime]:
    """The sort key of a list ordered by start date, then by time recorded."""
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("not a day and a time")
    return date.fromisoformat(value[0]), datetime.fromisoformat(value[1])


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


def parse_cursor(cursor: str) -> tuple[str, UUID] | None:
    """The raw (sort key, id) pair, or None when the cursor is not one of ours.

    For routes that compare the key in SQL as text-cast values; `decode_cursor`
    is the variant that parses the key and raises the problem itself.
    """
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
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

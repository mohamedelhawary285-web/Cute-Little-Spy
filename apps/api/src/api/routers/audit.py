"""The tenant audit log (spec 001 contract §2.7, T075; FR-042, FR-048).

`GET /audit-log` -- Owner and Admin, own tenant only. JSON by default;
`?format=csv` returns the same rows as a UTF-8 CSV with a BOM, for a
spreadsheet.

Four rules shape this file:

* **Own tenant only, twice.** RLS on `audit_log` already limits a caller to
  the tenants where they are Owner or Admin; the query still names
  `tenant_id = $1` explicitly (Principle VI -- no layer assumes another has
  checked), so a filter naming another tenant's entity id finds nothing.
* **Everything is fetched inside the handler.** The request's connection and
  transaction are released when the handler returns, so the CSV is built from
  rows already in memory -- never from a cursor iterated after the return.
* **`security_events` has no route here, in any form** (FR-048). A tenant
  administrator can never learn that a probe was aimed at their tenant, so
  this module reads `audit_log` and the names of the people in it, and nothing
  else.
* **Names are read, never stored** (spec 002 FR-044). `app.audit_actor_names`
  (0073) gives each actor's name as it is now, and none for an erased person.

Query parameters arrive as strings and are validated here rather than by
FastAPI's own coercion, so every rejection is the catalogue's
`validation_failed` problem with `errors[]`, never the framework's default 422
body.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel

from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.require_role import require_role
from api.pagination import DEFAULT_LIMIT, MAX_LIMIT, decode_cursor, iso_z, page_of
from api.problems import ProblemException, problem

router = APIRouter(tags=["audit"])

#: The action shape `audit_log.action` is CHECKed against (data-model §4.8).
_ACTION_RE = re.compile(r"^[a-z][a-z_]*\.[a-z][a-z_]*$")

#: Free-text filters are bounded so a request cannot ship an arbitrarily large
#: parameter into a query plan.
_MAX_TEXT = 200

#: Column order of both the JSON items and the CSV export.
COLUMNS = (
    "id",
    "created_at",
    "actor_id",
    "actor_type",
    "action",
    "entity_type",
    "entity_id",
    "metadata",
    # Spec 002 FR-044: at the end, so no older reader of the file is shifted.
    "actor_name",
    "actor_erased",
)

#: A cell a spreadsheet would evaluate as a formula (CSV injection). `\t` and
#: `\r` are included with the four the OWASP guidance names first, because
#: several spreadsheet programs strip them before deciding.
_FORMULA_LEAD = ("=", "+", "-", "@", "\t", "\r")

_UTF8_BOM = "﻿"


def _parse_datetime(raw: str) -> datetime | None:
    """A timezone-aware datetime, or None when `raw` is not one.

    A naive value is refused rather than assumed UTC: the contract's times
    carry an explicit offset, and guessing would shift a filter by hours.
    """
    try:
        value = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if value.tzinfo is None:
        return None
    try:
        # Normalised here, so an offset that pushes the value past year 1 or
        # 9999 is the caller's 422 rather than an overflow while binding.
        return value.astimezone(UTC)
    except OverflowError:
        return None


def _parse_int(raw: str | None, default: int, low: int, high: int) -> int | None:
    if raw is None:
        return default
    # ASCII digits only (`"²".isdigit()` is True), and short: the bound below
    # is checked after conversion, so the length cap is what keeps a huge
    # digit string from reaching `int()`.
    if not (raw.isascii() and raw.isdigit()) or len(raw) > 10:
        return None
    value = int(raw)
    if not low <= value <= high:
        return None
    return value


def _neutralise(cell: str) -> str:
    """Prefix a would-be formula with `'` so a spreadsheet shows it as text."""
    if cell.startswith(_FORMULA_LEAD):
        return "'" + cell
    return cell


async def _actors(db: Any, tenant_id: UUID, rows: list[Any]) -> dict[UUID, Any]:
    """The current name and erased mark of everyone who acted in `rows`."""
    ids = {row["actor_id"] for row in rows if row["actor_id"] is not None}
    if not ids:
        return {}
    found = await db.fetch(
        "select user_id, full_name, erased from app.audit_actor_names($1, $2::uuid[])",
        tenant_id,
        list(ids),
    )
    return {actor["user_id"]: actor for actor in found}


def _item(row: Any, actors: dict[UUID, Any]) -> dict[str, Any]:
    actor = actors.get(row["actor_id"])
    return {
        "id": row["id"],
        "created_at": iso_z(row["created_at"]),
        "actor_id": str(row["actor_id"]) if row["actor_id"] is not None else None,
        "actor_type": row["actor_type"],
        "action": row["action"],
        "entity_type": row["entity_type"],
        "entity_id": str(row["entity_id"]) if row["entity_id"] is not None else None,
        "metadata": json.loads(row["metadata"]),
        "actor_name": actor["full_name"] if actor is not None else None,
        "actor_erased": actor["erased"] if actor is not None else False,
    }


def _csv_cell(column: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if column == "metadata":
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    else:
        text = str(value)
    return _neutralise(text)


def _to_csv(items: list[dict[str, Any]]) -> str:
    """RFC 4180: CRLF line ends, fields quoted where they need it, `""` escapes."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(COLUMNS)
    for item in items:
        writer.writerow([_csv_cell(column, item[column]) for column in COLUMNS])
    return _UTF8_BOM + buffer.getvalue()


@dataclass(frozen=True)
class _Filters:
    """The filters of a read, checked; None where the caller named none."""

    action: str | None
    entity_type: str | None
    entity_id: UUID | None
    start: datetime | None
    end: datetime | None


def _read_filters(
    action: str | None,
    entity_type: str | None,
    entity_id: str | None,
    from_: str | None,
    to: str | None,
    errors: list[dict[str, str]],
) -> _Filters:
    """The filters as values. What is wrong with them is added to `errors`."""
    if action is not None and (len(action) > _MAX_TEXT or not _ACTION_RE.match(action)):
        errors.append({"field": "action", "code": "invalid_format"})
    if entity_type is not None and not 0 < len(entity_type) <= _MAX_TEXT:
        errors.append({"field": "entity_type", "code": "invalid_length"})
    elif entity_type is not None and "\x00" in entity_type:
        errors.append({"field": "entity_type", "code": "invalid_format"})

    entity_uuid: UUID | None = None
    if entity_id is not None:
        try:
            entity_uuid = UUID(entity_id)
        except ValueError:
            errors.append({"field": "entity_id", "code": "invalid_uuid"})

    start = None if from_ is None else _parse_datetime(from_)
    if from_ is not None and start is None:
        errors.append({"field": "from", "code": "invalid_datetime"})
    end = None if to is None else _parse_datetime(to)
    if to is not None and end is None:
        errors.append({"field": "to", "code": "invalid_datetime"})
    if start is not None and end is not None and start > end:
        errors.append({"field": "from", "code": "after_to"})
    return _Filters(action, entity_type, entity_uuid, start, end)


async def _read_rows(
    db: Any,
    tenant_id: UUID,
    filters: _Filters,
    *,
    after: tuple[Any, Any] | None = None,
    limit: int | None = None,
) -> list[Any]:
    """The matching entries, newest first; all of them without a `limit`.

    `from` is inclusive and `to` exclusive: two adjacent windows never count
    one entry twice.
    """
    sql = """
        select id, created_at, actor_id, actor_type::text as actor_type, action,
               entity_type, entity_id, metadata::text as metadata
          from public.audit_log
         where tenant_id = $1
           and ($2::text is null or action = $2)
           and ($3::text is null or entity_type = $3)
           and ($4::uuid is null or entity_id = $4)
           and ($5::timestamptz is null or created_at >= $5)
           and ($6::timestamptz is null or created_at < $6)
    """
    args: list[Any] = [
        tenant_id,
        filters.action,
        filters.entity_type,
        filters.entity_id,
        filters.start,
        filters.end,
    ]
    if after is not None:
        sql += " and (created_at, id) < ($7, $8)"
        args += after
    sql += " order by created_at desc, id desc"
    if limit is not None:
        sql += f" limit {limit:d}"
    return await db.fetch(sql, *args)


async def _record_download(
    db: Any, tenant_id: UUID, rows: int, asked: dict[str, str | None]
) -> None:
    metadata = {"rows": rows, **{k: v for k, v in asked.items() if v is not None}}
    await db.execute(
        "select audit.write($1, 'audit_log.exported', 'audit_log', null, $2::jsonb)",
        tenant_id,
        json.dumps(metadata),
    )


def _csv_response(items: list[dict[str, Any]]) -> Response:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return Response(
        content=_to_csv(items).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="audit-log-{stamp}.csv"'
        },
    )


class AuditEntry(BaseModel):
    id: int
    created_at: str
    actor_id: str | None
    actor_type: str
    action: str
    entity_type: str
    entity_id: str | None
    metadata: dict[str, Any]
    actor_name: str | None
    actor_erased: bool


class AuditLogPage(BaseModel):
    """http-api §1: `next_cursor` is always present, null on the last page."""

    items: list[AuditEntry]
    next_cursor: str | None


@router.get(
    "/audit-log",
    summary="Read the tenant's audit log",
    responses={
        200: {
            # Documents the JSON page; the handler still builds it directly so
            # the CSV branch can return its own `Response`.
            "model": AuditLogPage,
            "description": "Audit entries, newest first. JSON by default; "
            "`?format=csv` returns `text/csv` (UTF-8 with a BOM).",
            "content": {"text/csv": {"schema": {"type": "string"}}},
        }
    },
)
@contract("stable")
async def read_audit_log(
    request: Request,
    tenant: Annotated[TenantContext, Depends(require_role("owner", "admin"))],
    action: Annotated[str | None, Query()] = None,
    entity_type: Annotated[str | None, Query()] = None,
    entity_id: Annotated[str | None, Query()] = None,
    from_: Annotated[str | None, Query(alias="from")] = None,
    to: Annotated[str | None, Query()] = None,
    limit: Annotated[str | None, Query(description="1..200, default 50")] = None,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    format: Annotated[
        str | None, Query(description="`json` (default) or `csv`")
    ] = None,
) -> Any:
    errors: list[dict[str, str]] = []
    filters = _read_filters(action, entity_type, entity_id, from_, to, errors)
    page_size = _parse_int(limit, DEFAULT_LIMIT, 1, MAX_LIMIT)
    if page_size is None:
        errors.append({"field": "limit", "code": "out_of_range"})
    after = None
    if cursor is not None:
        try:
            after = decode_cursor(request, cursor, row_id=int)
        except ProblemException:
            errors.append({"field": "cursor", "code": "invalid_cursor"})
    if format not in (None, "json", "csv"):
        errors.append({"field": "format", "code": "unsupported"})
    if errors or page_size is None:
        raise problem(request, "validation_failed", errors=errors)

    db, tenant_id = request.state.db, tenant.tenant_id
    if format == "csv":
        # Every matching row: it is the export, not a page.
        rows = await _read_rows(db, tenant_id, filters)
        actors = await _actors(db, tenant_id, rows)
        items = [_item(row, actors) for row in rows]
        # After the read, so the file never holds its own entry.
        asked = {
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "from": from_,
            "to": to,
        }
        await _record_download(db, tenant_id, len(items), asked)
        return _csv_response(items)

    # One extra row tells whether another page exists, without a count(*).
    rows = await _read_rows(db, tenant_id, filters, after=after, limit=page_size + 1)
    rows, next_cursor = page_of(
        rows, page_size, key=lambda r: r["created_at"], row_id=lambda r: r["id"]
    )
    actors = await _actors(db, tenant_id, rows)
    return {"items": [_item(row, actors) for row in rows], "next_cursor": next_cursor}

"""Create, edit and delete for companies and the thirteen dimensions (spec 004 T032).

**The database is the sole audit writer.** Each market-data table carries an
audit trigger that records exactly one `audit_log` row per INSERT, UPDATE and
DELETE, in the same transaction, for every write path -- this service, a
security-definer function, or a direct client write (data-model §5,
sql-interface §6, FR-007). This service therefore never calls `audit.write`:
a second writer would double every row.

**`review_state` is never written.** It is withheld from the client grants
(FR-006); naming it in an INSERT would fail for the Analyst's role. The column
default and `app.tg_review_state_draft_only()` make `draft` the only reachable
state, so this path leaves the column out entirely and refuses -- as a
programming error -- any values mapping that names it. The HTTP layer refuses
the body key first, as `review_state_not_writable`.

**FX writes name their expected base** (data-model §4.12, migration 0055).
The comparison is the database's: the service hands the caller's value to
`tg_fx_rates_zz_expected_base` as the transaction-local setting
`app.expected_base_currency`, and the trigger takes the tenant's FX lock,
re-reads the base on a fresh snapshot and raises P0023 (moved) or P0024
(none supplied). The setting is written on EVERY FX write -- as '' when the
caller named none, which the trigger reads as absent and refuses. Do not skip
that write: the setting lives until the transaction ends, so a later write
would otherwise inherit an earlier write's base.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Mapping
from uuid import UUID

import asyncpg

from py_core.domain.market_data import DEFAULT_METHOD, Dimension
from py_core.repositories.base import Connection, RecordNotFound
from py_core.repositories.market_data import repository_for
from py_core.repositories.reviews import translate_review_error

__all__ = ["MarketDataService", "NotCorrectable", "OutOfScope"]


class OutOfScope(Exception):
    """A Field Supervisor's write reaches outside their assigned regions."""


class NotCorrectable(Exception):
    """A Field Supervisor's edit of a record nobody asked them to correct."""


def _jsonable(value: Any) -> Any:
    """One change value as `app.edit_approved_record`'s JSON can carry it.

    The function casts each value back with the column's own type
    (0047), so what matters is the TEXT Postgres parses: decimals as
    fixed-point strings (never a float), dates and timestamps as ISO, a
    point as WKT -- `extensions.geography` parses `POINT(long lat)`.
    """
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, tuple):
        lat, long = value
        return f"POINT({float(long)} {float(lat)})"
    raise ValueError(f"cannot carry {type(value).__name__} to an approved edit")


class MarketDataService:
    """Market-data writes and reads for one acting tenant, on the request's
    connection (and so inside its transaction and under its RLS claims)."""

    def __init__(self, conn: Connection, tenant_id: UUID) -> None:
        self.conn = conn
        self.tenant_id = tenant_id

    def _repo(self, dim: Dimension):  # noqa: ANN202 -- registry-built class
        return repository_for(dim, self.conn, self.tenant_id)

    @staticmethod
    def _refuse_review_state(values: Mapping[str, Any]) -> None:
        if "review_state" in values:
            raise ValueError("review_state is never written by this path (FR-006)")

    async def _expect_base(self, dim: Dimension, expected: str | None) -> None:
        """Pass THIS write's expected base to the 0055 trigger.

        Set on every FX write, to '' when the caller named none (the trigger
        reads '' as absent and refuses with P0024). The setting lives until
        the transaction ends, so skipping it would let a later write in the
        same transaction inherit an earlier write's base -- accepted under an
        expectation it never stated (review finding)."""
        if dim.fx:
            await self.conn.execute(
                "select set_config('app.expected_base_currency', $1, true)",
                expected or "",
            )

    async def _resolve_category(
        self, dim: Dimension, values: Mapping[str, Any]
    ) -> dict[str, Any]:
        """market-share's `category` text -> `category_id` (data-model §4).

        The one request-only rule this service owns. `app.resolve_product_category`
        finds or creates the category for the tenant and carries its own
        role guard, so a Viewer can never reach it (the route already refuses
        the write). A null text clears the segment.
        """
        row = dict(values)
        if dim.slug != "market-share" or "category" not in row:
            return row
        name = row.pop("category")
        row["category_id"] = await self.conn.fetchval(
            "select app.resolve_product_category($1, $2)", self.tenant_id, name
        )
        return row

    async def get(self, dim: Dimension, entity_id: UUID) -> Any:
        return await self._repo(dim).get(entity_id)

    async def page(
        self,
        dim: Dimension,
        filters: Mapping[str, Any],
        *,
        after: tuple[datetime, UUID] | None,
        limit: int,
        approved_only: bool = False,
    ) -> list[Any]:
        return await self._repo(dim).page(
            filters, after=after, limit=limit, approved_only=approved_only
        )

    async def count(
        self,
        dim: Dimension,
        filters: Mapping[str, Any],
        *,
        approved_only: bool = False,
    ) -> int:
        return await self._repo(dim).count(filters, approved_only=approved_only)

    async def create(
        self,
        dim: Dimension,
        values: Mapping[str, Any],
        *,
        expected_base_currency: str | None = None,
    ) -> Any:
        self._refuse_review_state(values)
        row = dict(values)
        if row.get("method") is None:
            row["method"] = DEFAULT_METHOD.value
        await self._expect_base(dim, expected_base_currency)
        return await self._repo(dim).insert(await self._resolve_category(dim, row))

    async def submit(self, dim: Dimension, values: Mapping[str, Any]) -> Any:
        """Send one record in as a Field Supervisor (ADR 0020).

        `app.submit_field_record` stores it as `submitted`, never `draft`, and
        only inside a region assigned to the caller with `can_submit`."""
        self._refuse_review_state(values)
        row = await self._resolve_category(dim, values)
        if row.get("method") is None:
            row["method"] = DEFAULT_METHOD.value
        try:
            made = await self.conn.fetchval(
                "select app.submit_field_record($1, $2, $3::jsonb)",
                self.tenant_id,
                dim.table,
                json.dumps({col: _jsonable(value) for col, value in row.items()}),
            )
        except asyncpg.PostgresError as exc:
            if exc.sqlstate == "P0028":
                raise OutOfScope from exc
            raise
        return await self._repo(dim).get(made)

    async def correct(
        self, dim: Dimension, entity_id: UUID, values: Mapping[str, Any]
    ) -> Any:
        """Edit one's own record as a Field Supervisor, after a correction was
        asked for. The UPDATE policy (0074) is the rule; the read before it only
        tells the refusals apart. A record not yet approved is visible to its
        sender alone, so what the policy still refuses is the region: one the
        caller has lost, or one they would move the record to."""
        self._refuse_review_state(values)
        values = await self._resolve_category(dim, values)
        if await self._state_of(dim, entity_id) != "correction_requested":
            raise NotCorrectable
        try:
            return await self._repo(dim).update(entity_id, values)
        except (RecordNotFound, asyncpg.InsufficientPrivilegeError) as exc:
            raise OutOfScope from exc

    async def update(
        self,
        dim: Dimension,
        entity_id: UUID,
        values: Mapping[str, Any],
        *,
        expected_base_currency: str | None = None,
        reason: str | None = None,
    ) -> Any:
        """Edit one record -- spec 004's path, or the controlled approved-edit
        one when the target is `approved` (spec 005 T022, FR-009).

        The branch is decided by a read of the row's CURRENT state: the
        direct UPDATE would die on `tg_reviewed_row_lock` (0045) for an
        approved row, and reading first keeps the refusal attributable to
        the policy rather than to a trigger. A row that moves between the
        read and the definer call answers what the contract names: the
        function's "not approved anymore" is `invalid_transition` 409 (the
        concurrent-reopen case).
        """
        self._refuse_review_state(values)
        values = await self._resolve_category(dim, values)
        await self._expect_base(dim, expected_base_currency)
        if dim.fx or await self._state_of(dim, entity_id) != "approved":
            return await self._repo(dim).update(entity_id, values)
        await self._edit_approved(dim, entity_id, values, reason)
        return await self._repo(dim).get(entity_id)

    async def _state_of(self, dim: Dimension, entity_id: UUID) -> str | None:
        """The row's current review_state, or the one refusal path.

        The read takes NO lock, and that is safe against a concurrent
        approval by DESIGN: the ordinary write that follows it runs as a
        client session, and `app.tg_reviewed_row_lock` (0045, which added
        `approved` to the guarded states) refuses a client UPDATE or
        DELETE of an approved row outright -- so a record that becomes
        approved between this read and the write is refused with 42501
        (`forbidden` 403) at the write itself, never modified through the
        ordinary path. The database is the race's guard; this read only
        chooses which controlled path to take.
        """
        if dim.fx:
            return None
        return (await self._repo(dim).get(entity_id))["review_state"]

    async def _edit_approved(
        self,
        dim: Dimension,
        entity_id: UUID,
        values: Mapping[str, Any],
        reason: str | None,
    ) -> None:
        """`app.edit_approved_record`: the tenant's policy decides what the
        edit does; the version row, the review entry and the audit entry
        are written by the function, in this transaction."""
        changes = {col: _jsonable(value) for col, value in values.items()}
        try:
            await self.conn.execute(
                "select app.edit_approved_record($1, $2, $3::jsonb, $4)",
                dim.table,
                entity_id,
                json.dumps(changes),
                reason,
            )
        except asyncpg.PostgresError as exc:
            raise translate_review_error(
                exc,
                entity_type=dim.table,
                entity_id=entity_id,
                tenant_id=self.tenant_id,
            ) from exc

    async def delete(
        self,
        dim: Dimension,
        entity_id: UUID,
        *,
        expected_base_currency: str | None = None,
        reason: str | None = None,
    ) -> None:
        """Delete one record -- spec 004's path, or `app.delete_approved_record`
        when the target is `approved` (spec 005 T022, FR-010: Owner/Admin and
        a mandatory reason, decided by the function; the route refuses a
        missing reason first so the answer is the API's own 422 shape)."""
        await self._expect_base(dim, expected_base_currency)
        if dim.fx or await self._state_of(dim, entity_id) != "approved":
            await self._repo(dim).delete(entity_id)
            return
        try:
            await self.conn.execute(
                "select app.delete_approved_record($1, $2, $3)",
                dim.table,
                entity_id,
                reason,
            )
        except asyncpg.PostgresError as exc:
            raise translate_review_error(
                exc,
                entity_type=dim.table,
                entity_id=entity_id,
                tenant_id=self.tenant_id,
            ) from exc

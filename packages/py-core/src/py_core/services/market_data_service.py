"""Create, edit and delete for companies and the eleven dimensions (spec 004 T032).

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

from datetime import datetime
from typing import Any, Mapping
from uuid import UUID

from py_core.domain.market_data import DEFAULT_METHOD, Dimension
from py_core.repositories.base import Connection
from py_core.repositories.market_data import repository_for

__all__ = ["MarketDataService"]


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

    async def get(self, dim: Dimension, entity_id: UUID) -> Any:
        return await self._repo(dim).get(entity_id)

    async def page(
        self,
        dim: Dimension,
        filters: Mapping[str, Any],
        *,
        after: tuple[datetime, UUID] | None,
        limit: int,
    ) -> list[Any]:
        return await self._repo(dim).page(filters, after=after, limit=limit)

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
        return await self._repo(dim).insert(row)

    async def update(
        self,
        dim: Dimension,
        entity_id: UUID,
        values: Mapping[str, Any],
        *,
        expected_base_currency: str | None = None,
    ) -> Any:
        self._refuse_review_state(values)
        await self._expect_base(dim, expected_base_currency)
        return await self._repo(dim).update(entity_id, values)

    async def delete(
        self,
        dim: Dimension,
        entity_id: UUID,
        *,
        expected_base_currency: str | None = None,
    ) -> None:
        await self._expect_base(dim, expected_base_currency)
        await self._repo(dim).delete(entity_id)

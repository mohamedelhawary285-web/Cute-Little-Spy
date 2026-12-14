"""The tenant-scoped repository base (spec 001 T044; FR-003a, research RD-06).

**Every query carries the acting tenant by construction.** A repository is
built for one tenant and every read filters on `tenant_id = <that tenant>` in
the SQL it issues, so an identifier belonging to another tenant returns zero
rows -- exactly as an unknown identifier does. RLS enforces the same rule
underneath (Principle VI: no layer assumes another checked).

**One refusal path.** A missing row raises `RecordNotFound`, from `get` and
from nowhere else, and nothing here -- or anywhere on the response path --
branches on "exists in another tenant". The API turns the exception into one
`not_found` body for every cause; whether the miss was a cross-tenant probe is
decided by the database after the response is sent (`audit.record_id_probe`,
migration 0053), so neither the body nor the timing can tell the two apart.

Identifiers are never interpolated from input: the table and column names are
class-level constants checked against a strict pattern when the class is
defined, and every value travels as a bind parameter.
"""

from __future__ import annotations

import re
from typing import Any, ClassVar, Protocol, Sequence
from uuid import UUID

__all__ = ["Connection", "RecordNotFound", "TenantRepository"]

_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")


class Connection(Protocol):
    """The subset of an asyncpg connection a repository uses."""

    async def fetchrow(self, query: str, *args: Any) -> Any: ...
    async def fetch(self, query: str, *args: Any) -> list[Any]: ...
    async def fetchval(self, query: str, *args: Any) -> Any: ...
    async def execute(self, query: str, *args: Any) -> str: ...


class RecordNotFound(LookupError):
    """An identifier that is not a row of the acting tenant -- for whatever reason.

    Carries what the post-response probe check needs, and nothing a response
    body may show: the API renders it as the catalogue's `not_found`.
    """

    def __init__(
        self, table: str, entity_id: UUID, tenant_id: UUID, *, write: bool
    ) -> None:
        super().__init__(f"{table} {entity_id} not found")
        self.table = table
        self.entity_id = entity_id
        self.tenant_id = tenant_id
        self.write = write


class TenantRepository:
    """Base for one tenant-owned table. Subclasses set `table` and `columns`."""

    table: ClassVar[str]
    columns: ClassVar[Sequence[str]] = ("*",)

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        table = getattr(cls, "table", None)
        if table is not None and not _IDENT.fullmatch(table):
            raise ValueError(
                f"{cls.__name__}.table {table!r} is not a plain identifier"
            )
        for col in cls.columns:
            if col != "*" and not _IDENT.fullmatch(col):
                raise ValueError(
                    f"{cls.__name__}.columns has {col!r}, not a plain identifier"
                )

    def __init__(self, conn: Connection, tenant_id: UUID) -> None:
        if tenant_id is None:
            raise ValueError("a tenant repository needs the acting tenant")
        self.conn = conn
        self.tenant_id = tenant_id

    @property
    def _select(self) -> str:
        return ", ".join(self.columns)

    async def get(self, entity_id: UUID, *, for_write: bool = False) -> Any:
        """The row, or `RecordNotFound` -- the one refusal path.

        `for_write` locks the row (`for update`) and marks a miss as a
        would-be write, so a probe is recorded as `cross_tenant_write`.
        """
        lock = " for update" if for_write else ""
        row = await self.conn.fetchrow(
            f"select {self._select} from public.{self.table}"
            f" where tenant_id = $1 and id = $2{lock}",
            self.tenant_id,
            entity_id,
        )
        if row is None:
            raise RecordNotFound(self.table, entity_id, self.tenant_id, write=for_write)
        return row

    async def list(
        self,
        *,
        where: str = "",
        args: Sequence[Any] = (),
        order_by: str = "id",
        limit: int = 100,
        offset: int = 0,
    ) -> list[Any]:
        """Rows of the acting tenant. `where` is a trusted SQL fragment written
        in the subclass, never input; its placeholders start at `$2` because
        `$1` is the tenant. `order_by` must be a plain column name."""
        if not _IDENT.fullmatch(order_by):
            raise ValueError(f"order_by {order_by!r} is not a plain identifier")
        if not 1 <= limit <= 1000 or offset < 0:
            raise ValueError("limit must be 1..1000 and offset non-negative")
        clause = f" and ({where})" if where else ""
        n = len(args)
        return await self.conn.fetch(
            f"select {self._select} from public.{self.table}"
            f" where tenant_id = $1{clause}"
            f" order by {order_by} limit ${n + 2} offset ${n + 3}",
            self.tenant_id,
            *args,
            limit,
            offset,
        )

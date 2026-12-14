"""Tenant-scoped repositories for companies and every market-data dimension
(spec 004 T031; data-model §5, FR-002/FR-003).

One repository class per table, built from the domain registry and extending
`TenantRepository`, so every statement carries `tenant_id = <acting tenant>`
and a cross-tenant id takes the one `RecordNotFound` path -- for reads, and for
an UPDATE or DELETE that matched nothing (RLS refuses a write by matching no
row, without an error).

**`review_state` is never named in a write.** The INSERT/UPDATE column list is
built from the caller's values, and `_check_writable` refuses any column the
dimension's grant set does not hold; `review_state` is in none of them, so the
column default and `app.tg_review_state_draft_only()` are what keep every row
at `draft` (T032).

All identifiers come from the registry; every value is a bind parameter.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, ClassVar, Mapping, Sequence
from uuid import UUID

from py_core.domain.market_data import COMPANIES, DIMENSIONS, Dimension
from py_core.repositories.base import Connection, RecordNotFound, TenantRepository

__all__ = ["GeoPoint", "MarketDataRepository", "repository_for", "select_list"]

#: PostGIS lives in the `extensions` schema on Supabase; every call is
#: schema-qualified so nothing depends on the connection's search_path.
_POINT = (
    "extensions.st_setsrid(extensions.st_makepoint(${x}, ${y}), 4326)"
    "::extensions.geography"
)


def select_list(dim: Dimension, alias: str = "") -> str:
    """The columns a read of `dim` returns, optionally qualified by `alias`
    (a registry constant, never input): `geom` comes back as `lat`/`long`."""
    q = f"{alias}." if alias else ""
    cols = [f"{q}{c}" for c in dim.columns]
    if dim.geo:
        cols.append(f"extensions.st_y({q}geom::extensions.geometry) as lat")
        cols.append(f"extensions.st_x({q}geom::extensions.geometry) as long")
    return ", ".join(cols)


#: List filters (http-api.md, "Filter parameters -- the other nine
#: dimensions"): parameter -> trusted predicate, `{}` is the bind placeholder
#: and `$1` is always the acting tenant.
_THROUGH_PRODUCT = (
    "product_id in (select p.id from public.products p"
    " where p.tenant_id = $1 and p.company_id = {})"
)
_FILTERS: Mapping[str, Mapping[str, str]] = {
    "products": {"company_id": "company_id = {}"},
    "headcount": {"company_id": "company_id = {}"},
    "market_share": {
        "company_id": "subject_company_id = {}",
        "product_id": "subject_product_id = {}",
        "region_id": "subject_region_id = {}",
    },
    "fx_rates": {"currency": "currency = {}"},
    **{
        t: {"product_id": "product_id = {}", "company_id": _THROUGH_PRODUCT}
        for t in ("features", "revenue", "reviews", "messaging", "store_images")
    },
}

GeoPoint = tuple[float, float]  # (lat, long), as the JSON carries it


class MarketDataRepository(TenantRepository):
    """Base for one dimension's table; subclasses set `dimension`."""

    dimension: ClassVar[Dimension]

    @property
    def _select(self) -> str:
        return select_list(self.dimension)

    def _check_writable(
        self, values: Mapping[str, Any], allowed: Sequence[str]
    ) -> None:
        bad = set(values) - set(allowed)
        if bad:
            # A programming error, never input: the router validates bodies
            # against the same registry before reaching here.
            raise ValueError(f"{self.table}: not writable here: {sorted(bad)}")

    def _assignments(
        self, values: Mapping[str, Any], first: int
    ) -> tuple[list[str], list[str], list[Any]]:
        """(columns, value expressions, bind args) for `values`, numbering
        placeholders from `$first`. `geom` takes two binds (long, lat)."""
        cols: list[str] = []
        exprs: list[str] = []
        args: list[Any] = []
        n = first
        for col, value in values.items():
            cols.append(col)
            if col == "geom" and value is not None:
                lat, long = value
                # PostGIS point order is (x = longitude, y = latitude).
                exprs.append(_POINT.format(x=n, y=n + 1))
                args.extend((float(long), float(lat)))
                n += 2
            else:
                exprs.append(f"${n}")
                args.append(value)
                n += 1
        return cols, exprs, args

    async def insert(self, values: Mapping[str, Any]) -> Any:
        self._check_writable(values, self.dimension.writable)
        cols, exprs, args = self._assignments(values, 2)
        return await self.conn.fetchrow(
            f"insert into public.{self.table} (tenant_id, {', '.join(cols)})"
            f" values ($1, {', '.join(exprs)})"
            f" returning {self._select}",
            self.tenant_id,
            *args,
        )

    async def update(self, entity_id: UUID, values: Mapping[str, Any]) -> Any:
        """The updated row, or `RecordNotFound` when the UPDATE matched nothing
        (unknown id, another tenant's id, or a row RLS hides)."""
        self._check_writable(values, self.dimension.updatable)
        if not values:
            raise ValueError("an update needs at least one column")
        cols, exprs, args = self._assignments(values, 3)
        sets = ", ".join(f"{c} = {e}" for c, e in zip(cols, exprs, strict=True))
        row = await self.conn.fetchrow(
            f"update public.{self.table} set {sets}"
            f" where tenant_id = $1 and id = $2"
            f" returning {self._select}",
            self.tenant_id,
            entity_id,
            *args,
        )
        if row is None:
            raise RecordNotFound(self.table, entity_id, self.tenant_id, write=True)
        return row

    async def delete(self, entity_id: UUID) -> None:
        """Delete one row, or `RecordNotFound` when the DELETE matched nothing."""
        status = await self.conn.execute(
            f"delete from public.{self.table} where tenant_id = $1 and id = $2",
            self.tenant_id,
            entity_id,
        )
        if not status.endswith(" 1"):
            raise RecordNotFound(self.table, entity_id, self.tenant_id, write=True)

    async def page(
        self,
        filters: Mapping[str, Any],
        *,
        after: tuple[datetime, UUID] | None,
        limit: int,
    ) -> list[Any]:
        """Up to `limit + 1` rows, newest first by `(created_at, id)`, strictly
        after the `after` keyset. `filters` keys must be this dimension's
        declared parameters; a `None` value is no filter."""
        known = _FILTERS.get(self.table, {})
        unknown = set(filters) - set(known)
        if unknown:
            raise ValueError(f"{self.table}: undeclared filters {sorted(unknown)}")
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be 1..1000")
        clauses: list[str] = []
        args: list[Any] = []
        for name in sorted(filters):
            value = filters[name]
            if value is None:
                continue
            args.append(value)
            clauses.append(known[name].format(f"${len(args) + 1}"))
        if after is not None:
            n = len(args) + 2
            clauses.append(f"(created_at, id) < (${n}, ${n + 1})")
            args.extend(after)
        where = "".join(f" and {c}" for c in clauses)
        return await self.conn.fetch(
            f"select {self._select} from public.{self.table}"
            f" where tenant_id = $1{where}"
            f" order by created_at desc, id desc limit ${len(args) + 2}",
            self.tenant_id,
            *args,
            limit + 1,
        )


_CLASSES: dict[str, type[MarketDataRepository]] = {}


def _class_for(dim: Dimension) -> type[MarketDataRepository]:
    cls = _CLASSES.get(dim.slug)
    if cls is None:
        cls = type(
            f"{dim.entity}Repository",
            (MarketDataRepository,),
            {"table": dim.table, "columns": dim.columns, "dimension": dim},
        )
        _CLASSES[dim.slug] = cls
    return cls


for _dim in (COMPANIES, *DIMENSIONS.values()):
    _class_for(_dim)


def repository_for(
    dim: Dimension, conn: Connection, tenant_id: UUID
) -> MarketDataRepository:
    """The repository for `dim`, bound to the acting tenant."""
    return _class_for(dim)(conn, tenant_id)

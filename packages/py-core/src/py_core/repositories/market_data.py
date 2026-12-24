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
    # A request-only key is a response name with no column behind it: it is
    # produced below, never selected as `q.column`.
    plain = [c for c in dim.columns if c not in dim.request_only]
    cols = [f"{q}{c}" for c in plain]
    if dim.slug == "market-share":
        # `category` is a request key, never a column: the response reads the
        # name back from the category the id names (data-model §4).
        cols.append(
            f"(select pc.name from public.product_categories pc"
            f" where pc.tenant_id = {q}tenant_id and pc.id = {q}category_id) as category"
        )
    if dim.geo:
        cols.append(f"extensions.st_y({q}geom::extensions.geometry) as lat")
        cols.append(f"extensions.st_x({q}geom::extensions.geometry) as long")
    if dim.base_view is not None:
        # The approved base-currency amount, or null when the row is not
        # approved or has no rate at its period's last day (research R5). The
        # view is the one definition of both, so the list and the figure agree.
        # The outer columns are qualified: unqualified, `tenant_id` and `id`
        # inside the subquery would resolve to the VIEW's own columns and the
        # subquery would return an arbitrary row's amount (measured).
        outer = q or f"{dim.table}."
        cols.append(
            f"(select bc.base_amount from public.{dim.base_view} bc"
            f" where bc.tenant_id = {outer}tenant_id and bc.id = {outer}id)"
            f" as base_amount"
        )
    return ", ".join(cols)


#: List filters (http-api.md, "Filter parameters -- the other nine
#: dimensions"): parameter -> trusted predicate, `{}` is the bind placeholder
#: and `$1` is always the acting tenant. A template with no `{}` is a flag:
#: it is added only when the route passes a true value (and the route passes
#: None for false, so `overall=false` is no filter rather than its opposite).
_THROUGH_PRODUCT = (
    "product_id in (select p.id from public.products p"
    " where p.tenant_id = $1 and p.company_id = {})"
)
_THROUGH_CATEGORY = (
    "product_id in (select p.id from public.products p"
    " where p.tenant_id = $1 and p.category_id = {})"
)
_FILTERS: Mapping[str, Mapping[str, str]] = {
    "products": {"company_id": "company_id = {}", "category_id": "category_id = {}"},
    "headcount": {
        "company_id": "company_id = {}",
        # The newest as_of per company; ties go to the newest record.
        "latest": "id in (select distinct on (h2.company_id) h2.id"
        " from public.headcount h2 where h2.tenant_id = $1"
        " order by h2.company_id, h2.as_of desc, h2.created_at desc, h2.id desc)",
    },
    "market_share": {
        "company_id": "subject_company_id = {}",
        "product_id": "subject_product_id = {}",
        "region_id": "subject_region_id = {}",
        "category_id": "category_id = {}",
        "overall": "category_id is null",
    },
    "fx_rates": {"currency": "currency = {}"},
    **{
        t: {
            "product_id": "product_id = {}",
            "company_id": _THROUGH_PRODUCT,
            **({"category_id": _THROUGH_CATEGORY} if t != "messaging" else {}),
            **({"name": "name = {}"} if t == "features" else {}),
        }
        for t in ("features", "reviews", "messaging", "store_images")
    },
    # The company is on the row itself since 0062: going through the product
    # (as the shared _THROUGH_PRODUCT does) misses every company-level figure.
    "revenue": {
        "product_id": "product_id = {}",
        "company_id": "company_id = {}",
        "category_id": _THROUGH_CATEGORY,
        "basis": "basis = {}",
        # A company-level row names no product; a product-level one does.
        "level": (
            "(case when {} = 'company' then product_id is null"
            " else product_id is not null end)"
        ),
        # A usable rate at the period's last day (research R5) -- the same rule
        # v_revenue_base_currency applies, written here because the list reads
        # the base table.
        "convertible": (
            "exists (select 1 from public.fx_rates f"
            " where f.tenant_id = $1"
            " and f.currency = revenue.currency"
            " and f.valid_from <= (pg_catalog.upper(app.period_label_range(revenue.period)) - 1))"
        ),
        # The label the route builds from `granularity` + `period_start`: one
        # exact label, so months are never added up into a quarter (R2).
        "period": "period = {}",
    },
    "sales_estimates": {
        "company_id": "company_id = {}",
        "product_id": "product_id = {}",
        "location_id": "location_id = {}",
        "basis": "basis = {}",
        "period": "period = {}",
    },
}

GeoPoint = tuple[float, float]  # (lat, long), as the JSON carries it

#: table -> the approved view whose rows ARE that table's approved data.
#: `approved_only` is answered by membership in the view itself, so the
#: archived-company rule (and any later change to it) cannot drift between
#: the drill-through and the figure it opens. `fx_rates` has no approved view:
#: it is review-exempt (spec 004 §4.12), so its state column is the whole rule.
_APPROVED_VIEWS: Mapping[str, str] = {
    "companies": "v_approved_companies",
    "products": "v_approved_products",
    "headcount": "v_approved_headcount",
    "features": "v_approved_features",
    "prices": "v_approved_prices",
    "revenue": "v_approved_revenue",
    "reviews": "v_approved_reviews",
    "messaging": "v_approved_messaging",
    "store_images": "v_approved_store_images",
    "locations": "v_approved_locations",
    "market_share": "v_approved_market_share",
    "sales_estimates": "v_approved_sales_estimates",
}

#: `latest` with `approved_only`: the same newest-per-company pick, but among
#: approved rows only -- otherwise a newer DRAFT wins the pick and is then
#: filtered out, hiding the approved record (review finding).
_LATEST_HEADCOUNT_APPROVED = (
    "id in (select distinct on (h2.company_id) h2.id"
    " from public.headcount h2 where h2.tenant_id = $1"
    " and h2.id in (select av.id from public.v_approved_headcount av"
    " where av.tenant_id = $1)"
    " order by h2.company_id, h2.as_of desc, h2.created_at desc, h2.id desc)"
)
_APPROVED_FLAGS: Mapping[tuple[str, str], str] = {
    ("headcount", "latest"): _LATEST_HEADCOUNT_APPROVED
}

#: `approved_only` extras, on top of the v_approved_* membership: a child row
#: is approved data only if its parent is too. `v_approved_features` tests the
#: feature's own state and the company's archive flag but not its product's
#: approval -- the normal approved list joins `v_approved_products` -- so an
#: approved feature under a draft product would otherwise stay in the page and
#: the total. Applied by `_clauses`, so both surfaces filter the same set.
_APPROVED_EXTRAS: Mapping[str, str] = {
    "features": (
        "product_id in (select p.id from public.v_approved_products p"
        " where p.tenant_id = $1)"
    )
}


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

    def _approved_clause(self) -> str:
        """The approved predicate of this table, matching its v_approved_* view.

        The view is the definition, not a copy of it: membership is exactly the
        set the figure counts, including the archived-company rule.
        """
        view = _APPROVED_VIEWS.get(self.table)
        if view is None:
            return "review_state = 'approved'"
        return f"id in (select av.id from public.{view} av where av.tenant_id = $1)"

    def _clauses(
        self,
        filters: Mapping[str, Any],
        after: tuple[datetime, UUID] | None,
        *,
        approved_only: bool = False,
    ) -> tuple[list[str], list[Any]]:
        """The WHERE clauses and binds for `filters` and the keyset `after`.

        `filters` keys must be this dimension's declared parameters; a `None`
        value is no filter. A flag template (no `{}`) is added as it stands.
        `approved_only` adds the v_approved_* predicate here, so every caller
        (a page and its total alike) filters the same set.
        """
        known = _FILTERS.get(self.table, {})
        unknown = set(filters) - set(known)
        if unknown:
            raise ValueError(f"{self.table}: undeclared filters {sorted(unknown)}")
        clauses: list[str] = []
        args: list[Any] = []
        for name in sorted(filters):
            value = filters[name]
            if value is None:
                continue
            template = known[name]
            if approved_only:
                template = _APPROVED_FLAGS.get((self.table, name), template)
            if "{}" in template:
                args.append(value)
                clauses.append(template.format(f"${len(args) + 1}"))
            else:
                clauses.append(template)
        if approved_only:
            clauses.append(self._approved_clause())
            extra = _APPROVED_EXTRAS.get(self.table)
            if extra is not None:
                clauses.append(extra)
        if after is not None:
            n = len(args) + 2
            clauses.append(f"(created_at, id) < (${n}, ${n + 1})")
            args.extend(after)
        return clauses, args

    async def page(
        self,
        filters: Mapping[str, Any],
        *,
        after: tuple[datetime, UUID] | None,
        limit: int,
        approved_only: bool = False,
    ) -> list[Any]:
        """Up to `limit + 1` rows, newest first by `(created_at, id)`, strictly
        after the `after` keyset -- filtered BEFORE the limit, so a page and
        `count` can never disagree."""
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be 1..1000")
        clauses, args = self._clauses(filters, after, approved_only=approved_only)
        where = "".join(f" and {c}" for c in clauses)
        return await self.conn.fetch(
            f"select {self._select} from public.{self.table}"
            f" where tenant_id = $1{where}"
            f" order by created_at desc, id desc limit ${len(args) + 2}",
            self.tenant_id,
            *args,
            limit + 1,
        )

    async def count(
        self, filters: Mapping[str, Any], *, approved_only: bool = False
    ) -> int:
        """The full number of rows `page` would walk through, under the same
        filters and the caller's own RLS.

        `approved_only` adds the same predicate the `v_approved_*` view carries
        -- so a drill-through count agrees with the figure it opens, and with
        the page beside it.
        """
        clauses, args = self._clauses(filters, None, approved_only=approved_only)
        where = "".join(f" and {c}" for c in clauses)
        total = await self.conn.fetchval(
            f"select count(*) from public.{self.table} where tenant_id = $1{where}",
            self.tenant_id,
            *args,
        )
        return int(total)

    async def count_unconvertible(self, filters: Mapping[str, Any]) -> int:
        """Approved rows the filters match that `v_*_base_currency` excludes.

        The difference between the approved list and the convertible one: a
        row with no rate at its period's last day (research R5) keeps its
        original amount on the list and is counted here, never zeroed. 0 for a
        dimension with no base-currency view.
        """
        if self.dimension.base_view is None:
            return 0
        clauses, args = self._clauses(filters, None, approved_only=True)
        where = "".join(f" and {c}" for c in clauses)
        total = await self.conn.fetchval(
            f"select count(*) from public.{self.table}"
            f" where tenant_id = $1{where}"
            f" and id not in (select bv.id from public.{self.dimension.base_view} bv"
            f" where bv.tenant_id = $1)",
            self.tenant_id,
            *args,
        )
        return int(total)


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

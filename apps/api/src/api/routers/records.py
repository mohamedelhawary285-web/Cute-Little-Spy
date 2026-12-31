"""Generic CRUD for the market-data dimensions (spec 004 T034, T042).

One concrete route per dimension and method, registered from the domain
registry by `register_crud` -- never a literal `/{dimension}` path parameter,
which would shadow `/tenant`, `/healthz` and `/readyz` by router order and
publish one useless operation (see `market_data.py`'s module docstring).

* **Read = any member, write = Owner/Admin/Analyst** (http-api.md, FR-008),
  through `require_role`, except for a **Field Supervisor** (ADR 0020). They
  are refused what belongs to no region (`analysis_only`), and they send in and
  correct their own records with a place (`has_place`), never delete. Which
  rows and which regions is row-level security's to say (0074); `require_scope`
  is not used, for the reason `market_data.py` records.
* **Lists read the base tables under RLS**, newest first by `(created_at, id)`
  with spec 001 cursor pagination, and accept exactly the parent ids the T042
  table names for the dimension -- any other parameter is undeclared and so
  ignored. The API adds no `review_state` filter: migration 0032 narrows a
  Viewer to approved rows in the base-table policy itself.
* **`GET /prices[/{id}]` and `GET /locations[/{id}]` are not here.** They are
  the drill-through surface in `market_data.py`, with C18's opt-in
  `review_state` parameter; this module registers only their writes.
* **Writes never name `review_state`** and never call `audit.write`: the
  per-table trigger is the sole audit writer (T032). Database refusals
  propagate to the app's handler, which maps them by SQLSTATE and constraint
  name (`problems.map_sqlstate`).
"""

import inspect
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, Response
from py_core.domain.analysis import GRANULARITIES
from py_core.domain.market_data import DIMENSIONS, Dimension
from py_core.repositories.reviews import InvalidTransition, ReviewValidationFailed
from py_core.services.market_data_service import (
    MarketDataService,
    NotCorrectable,
    OutOfScope,
)

from api import picture_files
from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.require_role import AnalysisReader, FieldWriter, Member, Writer
from api.deps.require_scope import refuse_out_of_scope
from api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_cursor, page_of
from api.problems import problem
from api.schemas.market_data import MODELS, DeleteReason, out, read_body
from api.schemas.patch_body import read_patch
from api.schemas.record_docs import body_extra, delete_extra, list_extra, read_extra

__all__ = ["register_crud", "router"]

ExpectedBase = Annotated[
    str | None,
    Header(alias="X-Expected-Base-Currency", pattern=r"^[A-Z]{3}$"),
]

#: Request-only fields: read from the body, never written as a column.
#: `reason` is the approved-edit / approved-deletion reason (spec 005 T022),
#: carried by the service to the definer functions.
_REQUEST_ONLY = ("expected_base_currency", "lat", "long", "reason")

#: The type each T042 list parameter is declared with.
_FILTER_TYPES: dict[str, Any] = {
    "company_id": Annotated[UUID | None, Query()],
    "product_id": Annotated[UUID | None, Query()],
    "region_id": Annotated[UUID | None, Query()],
    "location_id": Annotated[UUID | None, Query()],
    "currency": Annotated[str | None, Query(pattern=r"^[A-Z]{3}$")],
    # spec 015's foundational filters (contracts/http-api.md §3)
    "category_id": Annotated[UUID | None, Query()],
    "name": Annotated[str | None, Query(max_length=200)],
    "overall": Annotated[bool | None, Query()],
    "latest": Annotated[bool | None, Query()],
    # spec 015 US2 (contracts/http-api.md §4)
    "campaign_id": Annotated[UUID | None, Query()],
    "channel": Annotated[str | None, Query(max_length=100)],
    "status": Annotated[Literal["running", "upcoming", "ended"] | None, Query()],
    "granularity": Annotated[str | None, Query()],
    "period_start": Annotated[date | None, Query()],
}

#: Boolean filters that are a predicate only when TRUE: `overall=false` must
#: mean "no filter", not "rows that are a segment".
_FLAGS = ("overall", "latest")

router = APIRouter(tags=["market-data"])


def _name(dim: Dimension, verb: str, *, plural: bool = False) -> str:
    """`list_products`, `create_fx_rate`, ... -- the operation's function name:
    the slug for a list, the entity (CamelCase to snake_case) for one row."""
    if plural:
        return f"{verb}_{dim.slug.replace('-', '_')}"
    snake = re.sub(r"(?<!^)(?=[A-Z])", "_", dim.entity).lower()
    return f"{verb}_{snake}"


def _values(dim: Dimension, body: Any) -> dict[str, Any]:
    """The columns a body sets, with `{lat, long}` folded into `geom`."""
    values = {
        k: getattr(body, k) for k in body.model_fields_set if k not in _REQUEST_ONLY
    }
    if dim.geo and {"lat", "long"} & body.model_fields_set:
        values["geom"] = (
            None if body.lat is None else (body.lat, body.long)  # type: ignore[attr-defined]
        )
    return values


async def _period(
    request: Request, tenant: TenantContext, granularity: str | None, start: date | None
) -> Any:
    """The days of the named period, or None when no period is asked for.

    Both parameters or neither: half a period would silently be no filter.
    `app.analysis_period_bounds` decides what a period is, in the tenant's
    timezone, and refuses a date that does not begin one (P0022)."""
    if granularity is None and start is None:
        return None
    if granularity is None or start is None:
        missing = "period_start" if start is None else "granularity"
        raise problem(
            request,
            "validation_failed",
            errors=[{"field": missing, "code": "required"}],
        )
    if granularity not in GRANULARITIES:
        raise problem(request, "analysis_granularity_invalid")
    return await request.state.db.fetchval(
        "select daterange((lower(b.p) at time zone t.timezone)::date,"
        " (upper(b.p) at time zone t.timezone)::date)"
        " from public.tenants t, lateral (select app.analysis_period_bounds("
        "t.id, $2::app.analysis_period_granularity, $3::date) as p) b"
        " where t.id = $1",
        tenant.tenant_id,
        granularity,
        start,
    )


def _expected(body: Any) -> str | None:
    return getattr(body, "expected_base_currency", None)


def _declare(func: Any, extra: dict[str, Any]) -> None:
    """Publish `extra` (name -> annotation, default None unless a path id) as
    keyword parameters of `func`, which takes them through `**kw`. This is how
    one generic handler declares a per-dimension id name and filter set while
    FastAPI still sees -- and publishes -- exactly those parameters."""
    sig = inspect.signature(func)
    params = [p for p in sig.parameters.values() if p.kind != p.VAR_KEYWORD]
    for name, annotation in extra.items():
        default = inspect.Parameter.empty if annotation is UUID else None
        params.append(
            inspect.Parameter(
                name,
                inspect.Parameter.KEYWORD_ONLY,
                default=default,
                annotation=annotation,
            )
        )
    func.__signature__ = sig.replace(parameters=params)


@contextmanager
def _review_refusals(request: Request, tenant: TenantContext) -> Iterator[None]:
    """The refusals of the review rules and of a supervisor's area, as problems."""
    try:
        yield
    except OutOfScope:
        raise refuse_out_of_scope(request, tenant) from None
    except NotCorrectable:
        raise problem(request, "forbidden") from None
    except ReviewValidationFailed:
        # `app.edit_approved_record` or `app.delete_approved_record` refused
        # the request's own shape: reachable here only as the missing reason
        # (the column vocabulary is registry-validated before the call), so
        # the answer names that field.
        raise problem(
            request,
            "validation_failed",
            errors=[{"field": "reason", "code": "required"}],
        ) from None
    except InvalidTransition:
        # The record stopped being approved between the route's read and the
        # call (someone reopened it in the same instant): the contract names
        # this answer for the concurrent case.
        raise problem(request, "invalid_transition") from None


class _Records:
    """The routes of one dimension. Each `add_*` registers one operation."""

    def __init__(self, target: APIRouter, dim: Dimension, id_param: str) -> None:
        self.target = target
        self.dim = dim
        self.models = MODELS[dim.slug]
        self.id_param = id_param
        self.path = f"/{dim.slug}"
        self.item = f"{self.path}/{{{id_param}}}"
        self.reader = AnalysisReader if dim.analysis_only else Member
        self.writer = FieldWriter if dim.has_place else Writer
        self.added: list[str] = []

    def _add(self, func: Any, name: str, method: str, route: str, **kw: Any) -> None:
        func.__name__ = name
        contract("stable")(func)
        self.target.add_api_route(route, func, methods=[method], name=name, **kw)
        self.added.append(name)

    @staticmethod
    def _service(request: Request, tenant: TenantContext) -> MarketDataService:
        return MarketDataService(request.state.db, tenant.tenant_id)

    async def _present(self, *rows: Any) -> list[dict[str, Any]]:
        bodies = [out(self.dim, row) for row in rows]
        if self.dim.slug == "store-images":
            await picture_files.sign(bodies)
        return bodies

    def add_list(self) -> None:
        dim = self.dim

        async def list_rows(
            request: Request,
            tenant: self.reader,  # type: ignore[name-defined]
            approved_only: Annotated[bool, Query()] = False,
            cursor: Cursor = None,
            limit: Limit = DEFAULT_LIMIT,
            **filters: Any,
        ) -> dict[str, Any]:
            # A flag that is false is no filter at all (see _FLAGS).
            for flag in _FLAGS:
                if flag in filters and not filters[flag]:
                    filters[flag] = None
            if "period_start" in dim.filters:
                filters["period"] = await _period(
                    request,
                    tenant,
                    filters.pop("granularity"),
                    filters.pop("period_start"),
                )
            after = decode_cursor(request, cursor) if cursor is not None else None
            service = self._service(request, tenant)
            rows = await service.page(
                dim, filters, after=after, limit=limit, approved_only=approved_only
            )
            items, next_cursor = page_of(
                rows, limit, key=lambda r: r["created_at"], row_id=lambda r: r["id"]
            )
            body: dict[str, Any] = {
                "items": await self._present(*items),
                "next_cursor": next_cursor,
            }
            if approved_only:
                # contract §3: with approved_only=true the response adds
                # `total`, the full matching count -- the page is a window.
                body["total"] = await service.count(dim, filters, approved_only=True)
            return body

        # Exactly the dimension's T042 parameters, and no other.
        _declare(list_rows, {f: _FILTER_TYPES[f] for f in dim.filters})
        self._add(
            list_rows,
            _name(dim, "list", plural=True),
            "GET",
            self.path,
            response_model=self.models.page,
            summary=f"List {dim.slug}",
            openapi_extra=list_extra(dim),
        )

    def add_read(self) -> None:
        dim = self.dim

        async def read_row(
            request: Request,
            tenant: self.reader,  # type: ignore[name-defined]
            **kw: Any,
        ) -> dict[str, Any]:
            row = await self._service(request, tenant).get(dim, kw[self.id_param])
            return (await self._present(row))[0]

        _declare(read_row, {self.id_param: UUID})
        self._add(
            read_row,
            _name(dim, "read"),
            "GET",
            self.item,
            response_model=self.models.out,
            summary=f"Read one of {dim.slug}",
            openapi_extra=read_extra(dim),
        )

    def add_create(self) -> None:
        dim = self.dim

        async def create_row(
            request: Request,
            tenant: self.writer,  # type: ignore[name-defined]
        ) -> dict[str, Any]:
            body = await read_body(request, self.models.create)
            service = self._service(request, tenant)
            values = _values(dim, body)
            if tenant.is_scope_limited:
                with _review_refusals(request, tenant):
                    row = await service.submit(dim, values)
            else:
                row = await service.create(
                    dim, values, expected_base_currency=_expected(body)
                )
            return (await self._present(row))[0]

        self._add(
            create_row,
            _name(dim, "create"),
            "POST",
            self.path,
            status_code=201,
            response_model=self.models.out,
            summary=f"Create one of {dim.slug} "
            + (
                "(draft; submitted from a Field Supervisor)"
                if dim.has_place
                else "(always draft)"
            ),
            openapi_extra=body_extra(dim, self.models.create, create=True),
        )

    def add_update(self) -> None:
        dim = self.dim

        async def update_row(
            request: Request,
            tenant: self.writer,  # type: ignore[name-defined]
            **kw: Any,
        ) -> dict[str, Any]:
            body = await read_body(
                request, self.models.update, read_only=frozenset(dim.create_only)
            )
            values = _values(dim, body)
            if not values:
                raise problem(
                    request,
                    "validation_failed",
                    errors=[{"field": "", "code": "empty_patch"}],
                )
            service, row_id = self._service(request, tenant), kw[self.id_param]
            with _review_refusals(request, tenant):
                if tenant.is_scope_limited:
                    row = await service.correct(dim, row_id, values)
                else:
                    row = await service.update(
                        dim,
                        row_id,
                        values,
                        expected_base_currency=_expected(body),
                        reason=getattr(body, "reason", None),
                    )
            return (await self._present(row))[0]

        _declare(update_row, {self.id_param: UUID})
        self._add(
            update_row,
            _name(dim, "update"),
            "PATCH",
            self.item,
            response_model=self.models.out,
            summary=f"Edit one of {dim.slug}",
            openapi_extra=body_extra(dim, self.models.update, create=False),
        )

    def add_delete(self) -> None:
        dim = self.dim

        async def delete_row(request: Request, tenant: Writer, **kw: Any) -> Response:
            # DELETE has no body in spec 004; spec 005 T022 gives the reviewable
            # dimensions an optional `{reason}` one, mandatory when the row is
            # `approved` (FR-010) -- the service routes an approved target to
            # `app.delete_approved_record`, which demands it. An FX delete keeps
            # naming its expected base in the `X-Expected-Base-Currency` header
            # (http-api.md §FX rates) and ignores any body.
            reason = None
            if not dim.fx:
                body = await read_patch(request, DeleteReason, allow_empty=True)
                reason = body.reason
            await picture_files.note_removed(
                request, tenant.tenant_id, dim.slug, kw[self.id_param]
            )
            with _review_refusals(request, tenant):
                await self._service(request, tenant).delete(
                    dim,
                    kw[self.id_param],
                    expected_base_currency=kw.get("expected_base_currency"),
                    reason=reason,
                )
            return Response(status_code=204)

        _declare(
            delete_row,
            {
                self.id_param: UUID,
                **({"expected_base_currency": ExpectedBase} if dim.fx else {}),
            },
        )
        self._add(
            delete_row,
            _name(dim, "delete"),
            "DELETE",
            self.item,
            status_code=204,
            response_class=Response,
            summary=f"Delete one of {dim.slug}",
            openapi_extra=delete_extra(dim),
        )


def register_crud(
    target: APIRouter,
    dim: Dimension,
    *,
    reads: bool = True,
    id_param: str = "id",
) -> list[str]:
    """Register `dim`'s routes on `target`; return the function names added.

    `id_param` names the path parameter, so the writes of `prices` and
    `locations` share the template their existing reads publish
    (`/prices/{price_id}`): OpenAPI treats two templates differing only in the
    parameter name as the same path, and a document must not hold both.
    """
    records = _Records(target, dim, id_param)
    if reads:
        records.add_list()
        records.add_read()
    records.add_create()
    records.add_update()
    records.add_delete()
    return records.added


#: `prices` and `locations` keep their reads in `market_data.py`.
_DRILL_THROUGH = frozenset({"prices", "locations"})

#: ... under the path-parameter names those reads already publish.
_ID_PARAMS = {"prices": "price_id", "locations": "location_id"}

for _dim in DIMENSIONS.values():
    register_crud(
        router,
        _dim,
        reads=_dim.slug not in _DRILL_THROUGH,
        id_param=_ID_PARAMS.get(_dim.slug, "id"),
    )

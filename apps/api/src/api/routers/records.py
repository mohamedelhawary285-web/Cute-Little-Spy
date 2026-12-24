"""Generic CRUD for the market-data dimensions (spec 004 T034, T042).

One concrete route per dimension and method, registered from the domain
registry by `register_crud` -- never a literal `/{dimension}` path parameter,
which would shadow `/tenant`, `/healthz` and `/readyz` by router order and
publish one useless operation (see `market_data.py`'s module docstring).

* **Read = any member, write = Owner/Admin/Analyst** (http-api.md, FR-008),
  through `require_role`. Campaigns and promotions are read by the analysis
  readers only (spec 015 D66), so a Field Supervisor is refused. `require_scope` is not used, for the reason
  `market_data.py` records.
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
from datetime import date
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from py_core.domain.analysis import GRANULARITIES
from py_core.domain.market_data import DIMENSIONS, Dimension
from py_core.repositories.reviews import InvalidTransition, ReviewValidationFailed
from py_core.services.market_data_service import MarketDataService

from api import picture_files
from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.require_role import require_role
from api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_cursor, page_of
from api.problems import problem
from api.schemas.market_data import MODELS, DeleteReason, out, read_body
from api.schemas.patch_body import openapi_body, read_patch

__all__ = ["READERS", "WRITERS", "register_crud", "router"]

READERS = ("owner", "admin", "analyst", "viewer", "field_supervisor")
ANALYSIS_READERS = ("owner", "admin", "analyst", "viewer")
WRITERS = ("owner", "admin", "analyst")

Member = Annotated[TenantContext, Depends(require_role(*READERS))]
AnalysisReader = Annotated[
    TenantContext,
    Depends(require_role(*ANALYSIS_READERS, refusal="role_not_permitted")),
]
Writer = Annotated[TenantContext, Depends(require_role(*WRITERS))]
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


#: The FX problems an FX write can answer besides `validation_failed`
#: (http-api.md §FX rates), published by `contract.openapi_document`.
_FX_PROBLEMS = {
    "409": ["base_currency_moved"],
    "422": ["expected_base_currency_required"],
}
#: The named 422s EVERY market-data write can answer: a body naming
#: `review_state` (refused by `read_body` before validation) and a provenance
#: method whose writer does not exist yet (0015's manual-only trigger).
#: Declared per operation so the document never advertises another route's
#: slug. `cross_tenant_reference` is added per dimension below -- `companies`
#: has no composite FK to another tenant-owned table, so it cannot answer it.
_WRITE_422 = ["review_state_not_writable", "provenance_method_not_yet_supported"]

#: market-share: exactly one non-null subject (FR-009). Inside `allOf` so the
#: generated client keeps the shared properties (a top-level `oneOf` becomes a
#: bare union there); validators still enforce it.
_SUBJECTS = ("subject_company_id", "subject_product_id", "subject_region_id")
_ONE_SUBJECT = {
    "oneOf": [
        {
            "required": [chosen],
            "properties": {
                s: (
                    {"type": "string", "format": "uuid"}
                    if s == chosen
                    else {"type": "null"}
                )
                for s in _SUBJECTS
            },
        }
        for chosen in _SUBJECTS
    ]
}


#: A decimal sent as a string: plain or exponent notation, as `Decimal` parses
#: it. The precision limits are stated per field in `_DECIMAL_LIMITS`.
_DECIMAL_TEXT = r"^-?(\d+(\.\d*)?|\.\d+)([eE][-+]?\d+)?$"
_OFFER_VALUE = (
    "Above 0; at most 100 when `value_kind` is `percent`. "
    "At most 4 decimal places and 18 digits in all; refused, never rounded."
)
_DECIMAL_LIMITS = {
    "spend_estimate": "0 or more, at most 4 decimal places and 18 digits in all; "
    "refused, never rounded.",
    "amount": "At most 4 decimal places and 18 digits in all; refused, never rounded.",
    "rate_to_base": "Positive; at most 38 digits in fixed-point form.",
    "value": "Between 0 and 1; at most 38 digits in fixed-point form.",
    "confidence": "Between 0 and 1, at most 2 decimal places.",
}

#: `lat`/`long`: two numbers (set the point), two nulls (clear it), or neither
#: key (create: no point; PATCH: unchanged). `dependentRequired` alone checks
#: only that both KEYS are present, not that their values agree.
_POINT = {
    "oneOf": [
        {
            "required": ["lat", "long"],
            "properties": {"lat": {"type": "number"}, "long": {"type": "number"}},
        },
        {
            "required": ["lat", "long"],
            "properties": {"lat": {"type": "null"}, "long": {"type": "null"}},
        },
        {"not": {"anyOf": [{"required": ["lat"]}, {"required": ["long"]}]}},
    ]
}


def _tighten_decimals(properties: dict[str, Any]) -> None:
    """Publish each decimal field's accepted string syntax and limits."""
    for name, limits in _DECIMAL_LIMITS.items():
        field = properties.get(name)
        if not field:
            continue
        for branch in field.get("anyOf", []):
            if branch.get("type") == "string":
                branch["pattern"] = _DECIMAL_TEXT
        field["description"] = limits


def _body_extra(dim: Dimension, model: Any, *, create: bool) -> dict[str, Any]:
    """`openapi_extra` for a write body: the model, plus the rules the model
    alone cannot state (review findings: the document must say what the
    route enforces)."""
    extra = openapi_body(model)
    schema = extra["requestBody"]["content"]["application/json"]["schema"]
    properties = schema.get("properties", {})
    _tighten_decimals(properties)
    # Per operation: only what THIS write can answer.
    problems: dict[str, list[str]] = {"422": list(_WRITE_422)}
    if dim.slug != "companies":
        problems["422"].append("cross_tenant_reference")
    if dim.slug == "market-share":
        problems["422"].append("market_share_subject_invalid")
        # 0061's category check (a segment needs a company subject).
        problems["422"].append("category_requires_company")
        # 0060's period-label trigger.
        problems["422"].append("period_label_invalid")
    if dim.analysis_only:
        # campaigns_dates_chk, promotions_dates_chk (FR-019).
        problems["422"].append("date_range_invalid")
    if dim.slug == "promotions":
        properties["value"]["description"] = _OFFER_VALUE
        # promotions_same_company_*: what it names is another company's.
        problems["422"].append("company_mismatch")
    if dim.slug == "companies":
        # companies_own_unique_per_tenant, on create or kind -> own.
        problems["409"] = ["own_company_exists"]
    if dim.slug == "store-images":
        # store_images_subject_chk: exactly one of product_id and location_id.
        problems["422"].append("picture_subject_required")
    if dim.slug == "products":
        # products_*_sku_key.
        problems["409"] = ["duplicate_sku"]
    if dim.fx:
        schema["required"] = [*schema.get("required", []), "expected_base_currency"]
        # Non-null: a null expectation cannot authorize the write (0055).
        properties["expected_base_currency"] = {
            "type": "string",
            "pattern": r"^[A-Z]{3}$",
            "description": "The base currency this rate was computed against.",
        }
        # base_currency_moved (P0023) and the (tenant, currency, valid_from)
        # unique key.
        problems["409"] = ["base_currency_moved", "duplicate_fx_rate"]
        problems["422"].append("expected_base_currency_required")
    if dim.geo:
        schema.setdefault("allOf", []).append(_POINT)
        schema["description"] = (
            "`lat` and `long` together, or neither; on PATCH two explicit "
            "nulls clear the point and omitting both leaves it unchanged."
        )
    if dim.slug == "market-share":
        if create:
            schema.setdefault("allOf", []).append(_ONE_SUBJECT)
        else:
            schema["description"] = (
                "Exactly one subject must be set on the row AFTER the patch "
                "(market_share_subject_invalid otherwise)."
            )
    if not create and not dim.fx:
        # spec 005 T022: an `approved` target routes through the
        # approved-edit policies, so the edit can also answer the
        # Analyst-under-`allow_with_audit` refusal and the
        # concurrent-reopen 409.
        problems["403"] = ["forbidden"]
        # Merged, not overwritten: a companies/products PATCH can answer its
        # uniqueness 409 AND the approved-path invalid_transition.
        problems.setdefault("409", []).append("invalid_transition")
    extra["x-problems"] = problems
    return extra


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
    models = MODELS[dim.slug]
    path = f"/{dim.slug}"
    item = f"{path}/{{{id_param}}}"
    ident = {id_param: UUID}
    added: list[str] = []

    def add(func: Any, route: str, method: str, **kw: Any) -> None:
        contract("stable")(func)
        target.add_api_route(route, func, methods=[method], name=func.__name__, **kw)
        added.append(func.__name__)

    def service(request: Request, tenant: TenantContext) -> MarketDataService:
        return MarketDataService(request.state.db, tenant.tenant_id)

    async def present(*rows: Any) -> list[dict[str, Any]]:
        bodies = [out(dim, row) for row in rows]
        if dim.slug == "store-images":
            await picture_files.sign(bodies)
        return bodies

    if reads:
        Reader = AnalysisReader if dim.analysis_only else Member
        read_extra: dict[str, Any] = {}
        if dim.analysis_only:
            read_extra = {"x-problems": {"403": ["role_not_permitted"]}}
        list_extra = dict(read_extra)
        if "period_start" in dim.filters:
            list_extra["x-problems"] = {
                **read_extra.get("x-problems", {}),
                "422": ["analysis_granularity_invalid", "analysis_period_invalid"],
            }

        async def list_rows(
            request: Request,
            tenant: Reader,  # type: ignore[valid-type]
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
            rows = await service(request, tenant).page(
                dim, filters, after=after, limit=limit, approved_only=approved_only
            )
            items, next_cursor = page_of(
                rows, limit, key=lambda r: r["created_at"], row_id=lambda r: r["id"]
            )
            body: dict[str, Any] = {
                "items": await present(*items),
                "next_cursor": next_cursor,
            }
            if approved_only:
                # contract §3: with approved_only=true the response adds
                # `total`, the full matching count -- the page is a window.
                body["total"] = await service(request, tenant).count(
                    dim, filters, approved_only=True
                )
            return body

        # Exactly the dimension's T042 parameters, and no other.
        _declare(list_rows, {f: _FILTER_TYPES[f] for f in dim.filters})
        list_rows.__name__ = _name(dim, "list", plural=True)
        add(
            list_rows,
            path,
            "GET",
            response_model=models.page,
            summary=f"List {dim.slug}",
            openapi_extra=list_extra or None,
        )

        async def read_row(
            request: Request,
            tenant: Reader,  # type: ignore[valid-type]
            **kw: Any,
        ) -> dict[str, Any]:
            row = await service(request, tenant).get(dim, kw[id_param])
            return (await present(row))[0]

        _declare(read_row, ident)
        read_row.__name__ = _name(dim, "read")
        add(
            read_row,
            item,
            "GET",
            response_model=models.out,
            summary=f"Read one of {dim.slug}",
            openapi_extra=read_extra or None,
        )

    async def create_row(request: Request, tenant: Writer) -> dict[str, Any]:
        body = await read_body(request, models.create)
        row = await service(request, tenant).create(
            dim, _values(dim, body), expected_base_currency=_expected(body)
        )
        return (await present(row))[0]

    create_row.__name__ = _name(dim, "create")
    add(
        create_row,
        path,
        "POST",
        status_code=201,
        response_model=models.out,
        summary=f"Create one of {dim.slug} (always draft)",
        openapi_extra=_body_extra(dim, models.create, create=True),
    )

    async def update_row(request: Request, tenant: Writer, **kw: Any) -> dict[str, Any]:
        body = await read_body(
            request, models.update, read_only=frozenset(dim.create_only)
        )
        values = _values(dim, body)
        if not values:
            raise problem(
                request,
                "validation_failed",
                errors=[{"field": "", "code": "empty_patch"}],
            )
        try:
            row = await service(request, tenant).update(
                dim,
                kw[id_param],
                values,
                expected_base_currency=_expected(body),
                reason=getattr(body, "reason", None),
            )
        except ReviewValidationFailed:
            # `app.edit_approved_record` refused the request's own shape:
            # reachable here only as the mandatory `allow_with_audit`
            # reason (the column vocabulary is registry-validated before
            # the call), so the answer names that field.
            raise problem(
                request,
                "validation_failed",
                errors=[{"field": "reason", "code": "required"}],
            ) from None
        except InvalidTransition:
            # The record stopped being approved between the route's read
            # and the call (someone reopened it in the same instant): the
            # contract names this answer for the concurrent case.
            raise problem(request, "invalid_transition") from None
        return (await present(row))[0]

    _declare(update_row, ident)
    update_row.__name__ = _name(dim, "update")
    add(
        update_row,
        item,
        "PATCH",
        response_model=models.out,
        summary=f"Edit one of {dim.slug}",
        openapi_extra=_body_extra(dim, models.update, create=False),
    )

    async def delete_row(request: Request, tenant: Writer, **kw: Any) -> Response:
        # DELETE has no body in spec 004; spec 005 T022 gives the reviewable
        # dimensions an optional `{reason}` one, mandatory when the row is
        # `approved` (FR-010) -- the service routes an approved target to
        # `app.delete_approved_record`, which demands it. An FX delete keeps
        # naming its expected base in the `X-Expected-Base-Currency` header
        # (http-api.md §FX rates) and ignores any body.
        reason = None
        if not dim.fx:
            reason = (await read_patch(request, DeleteReason, allow_empty=True)).reason
        await picture_files.note_removed(
            request, tenant.tenant_id, dim.slug, kw[id_param]
        )
        try:
            await service(request, tenant).delete(
                dim,
                kw[id_param],
                expected_base_currency=kw.get("expected_base_currency"),
                reason=reason,
            )
        except ReviewValidationFailed:
            # An approved deletion without a (non-blank) reason.
            raise problem(
                request,
                "validation_failed",
                errors=[{"field": "reason", "code": "required"}],
            ) from None
        except InvalidTransition:
            raise problem(request, "invalid_transition") from None
        return Response(status_code=204)

    _declare(
        delete_row,
        {**ident, **({"expected_base_currency": ExpectedBase} if dim.fx else {})},
    )
    delete_row.__name__ = _name(dim, "delete")
    add(
        delete_row,
        item,
        "DELETE",
        status_code=204,
        response_class=Response,
        summary=f"Delete one of {dim.slug}",
        openapi_extra=(
            {
                "x-problems": _FX_PROBLEMS,
                "x-required-headers": ["X-Expected-Base-Currency"],
            }
            if dim.fx
            else {
                # Optional: a bodyless DELETE is conformant for the
                # non-approved rows (spec 005 T022); the reason is demanded
                # at runtime only when the target is `approved`.
                **openapi_body(DeleteReason, required=False),
                # spec 005 T022: an approved target answers the approved-path
                # refusals too -- the reason rule (422 carries the
                # ValidationProblem already) and the Owner/Admin gate (403).
                # company_in_use is companies' RESTRICT parent; `conflict` is
                # the mapper's fallback for any other blocked parent.
                "x-problems": {
                    "403": ["forbidden"],
                    "409": [
                        "invalid_transition",
                        "conflict",
                        *(["company_in_use"] if dim.slug == "companies" else []),
                    ],
                },
            }
        ),
    )
    return added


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

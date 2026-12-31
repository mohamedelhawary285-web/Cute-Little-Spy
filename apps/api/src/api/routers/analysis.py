"""The two analysis read routes (spec 010 T021, T036, T036a, T037, T048, T049).

The flow both routes share (T036): parse and validate the query parameters with
the route's own problem slugs (contract §6), canonicalize and digest the filter
set — the ten-competitor ceiling enforced BEFORE anything is hashed — then look
up the snapshot: fresh or stale is served as it stands (stale WITH its figures,
never blanked), absent goes to the inline compute under the 5-second bound, and
a bound that fires (or a snapshot registered born-stale) answers `computing`
after ensuring a queue job exists.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, Query, Request, Response

from api.contract import contract
from api.deps.active_tenant import TenantContext, TenantHeader, resolve_tenant
from api.deps.current_user import CurrentUser, current_user
from api.problems import ProblemException, problem
from api.schemas.analysis import (
    ComparisonResponse,
    ExecutiveFigures,
    ExecutiveResponse,
    ReviewQueueItem,
)
from api.security.security_events import note_refusal
from py_core.domain.analysis import (
    GRANULARITIES,
    MAX_COMPETITORS,
    filter_hash,
)

# `SnapshotState` MUST come from the repositories module, not from
# `api.schemas.analysis`, which defines a same-named StrEnum that is a
# DIFFERENT object. Both were imported here and the schemas one was silently
# shadowed. The `snap.state is SnapshotState.COMPUTING` comparisons below are
# identity checks against a value that comes from the repository, so swapping
# the import would make every one of them permanently False -- no error, just a
# `computing` snapshot that stops being recognised. The constructions below
# pass it into a schema-typed field, which is fine: both are StrEnum and
# pydantic coerces by value.
from py_core.repositories.analysis import AnalysisRepository, SnapshotState, ViewKind

__all__ = ["router"]

router = APIRouter(tags=["analysis"])

#: "Min role: Viewer" excludes the Field Supervisor (contract §1): roles are
#: never compared ordinally, so the permitted set is exactly these four.
ANALYSIS_ROLES = ("owner", "admin", "analyst", "viewer")


async def _analysis_tenant(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    x_tenant_id: TenantHeader = None,
) -> TenantContext:
    """The analysis gate: spec 001's dependency chain, the route's own slugs.

    `require_role` is the mechanism this router reuses (explicit role arrays,
    evaluated in the database on every request) — but this route's contract
    (spec 010 §6) names `role_not_permitted` for a non-permitted role where the
    frozen catalogue says `forbidden`, and `not_a_member` where it says
    `tenant_not_member`. Both are contract-of-record slugs for `/analysis/*`,
    so the shared resolution logic (spec 001's `resolve_tenant`, behaviour
    unchanged) is called directly and only the two names are translated.
    """
    try:
        tenant = await resolve_tenant(request, user)
    except ProblemException as exc:
        if exc.slug == "tenant_not_member":
            raise problem(request, "not_a_member") from exc
        raise
    ok = await request.state.db.fetchval(
        "select app.has_role($1, $2::app.member_role[])",
        tenant.tenant_id,
        list(ANALYSIS_ROLES),
    )
    if not ok:
        note_refusal(request, "role_refused", target_tenant=tenant.tenant_id)
        raise problem(request, "role_not_permitted")
    return tenant


def _uuid_param(request: Request, value: str | None, field: str) -> UUID | None:
    if value is None:
        return None
    try:
        return UUID(value)
    except ValueError as exc:
        raise problem(request, "validation_failed") from exc


def _parse_filters(
    request: Request,
    *,
    competitor_ids: list[str],
    granularity: str,
    period_start: str,
    region_id: str | None,
    product_category_id: str | None,
    project_id: str | None,
    require_competitors: bool,
) -> dict[str, Any]:
    """Validate the query parameters against contract §2 and §6, in order.

    The ceiling (FR-012) is enforced here, at the boundary, before anything is
    hashed — an eleventh competitor is refused with
    `comparison_too_many_competitors` 422 and is never truncated (T028's
    subject). A malformed uuid is `validation_failed`; an id that is well
    formed but belongs to another tenant (or none) is `not_found` 404 — the
    deliberate cross-tenant answer (contract §6).
    """
    if granularity not in GRANULARITIES:
        raise problem(request, "analysis_granularity_invalid")

    try:
        period = date.fromisoformat(period_start)
    except ValueError as exc:
        raise problem(request, "validation_failed") from exc

    ids: list[UUID] = []
    for raw in competitor_ids:
        try:
            ids.append(UUID(raw))
        except ValueError as exc:
            raise problem(request, "validation_failed") from exc
    if len(ids) > MAX_COMPETITORS:
        raise problem(request, "comparison_too_many_competitors")
    if require_competitors and not ids:
        raise problem(request, "comparison_no_competitors")

    region = _uuid_param(request, region_id, "region_id")
    category = _uuid_param(request, product_category_id, "product_category_id")
    project = _uuid_param(request, project_id, "project_id")

    return {
        "competitor_ids": [str(i) for i in sorted(set(ids))],
        "granularity": granularity,
        "period_start": period.isoformat(),
        "region_id": str(region) if region else None,
        "product_category_id": str(category) if category else None,
        "project_id": str(project) if project else None,
    }


async def _assert_filters_in_tenant(
    request: Request, tenant: TenantContext, filters: dict[str, Any]
) -> None:
    """Every supplied id must belong to the acting tenant (contract §6).

    A well-formed uuid that names a row of another tenant (or no row) is
    `not_found` 404 — a 403 would confirm the id exists somewhere. Validated as
    the caller, so RLS and the explicit tenant predicate agree.

    `project_id` gets the same §6 answer as soon as there is a table to
    validate it against: a well-formed uuid naming no membership row of this
    tenant is `not_found`. That is a tenancy-existence question, not a
    membership one — D25 forbids consulting whether the CALLER belongs to a
    project, and nothing here does; the caller's role remains the only
    access input. The membership table is the tenancy signal because it is
    the only project table any code artifact names — the projects table is
    spec `009`'s to land, and validating against a name this repo has not
    fixed would be inventing a contract. While `009` has not landed the
    table, the probe below raises `UndefinedTable` and the id is carried
    verbatim, as before — validating against a table that does not exist
    would be inventing one. Known edge, accepted until the projects table
    lands: a real project with no member companies is indistinguishable from
    an absent one here and answers 404; when `009` publishes the projects
    table the check retargets to its row and the memberless project narrows
    (contract §2). `product_category_id` is checked against
    `product_categories` (spec 015): the filter set carried the uuid before the
    table existed (data-model §6 lists it as a filter key), and now that it
    exists a foreign id answers the same 404.
    """
    db = request.state.db
    if filters["competitor_ids"]:
        found = await db.fetchval(
            """
            select count(*) from public.companies
             where tenant_id = $1 and id = any ($2::uuid[])
            """,
            tenant.tenant_id,
            filters["competitor_ids"],
        )
        if int(found) != len(filters["competitor_ids"]):
            raise problem(request, "not_found")
    if filters["region_id"] is not None:
        found = await db.fetchval(
            "select 1 from public.regions where tenant_id = $1 and id = $2",
            tenant.tenant_id,
            filters["region_id"],
        )
        if not found:
            raise problem(request, "not_found")
    if filters["product_category_id"] is not None:
        # spec 015: the category filter names a real row of this tenant now
        # that product_categories exists. Same §6 answer as region_id -- an id
        # of another tenant or none is 404, never 403. Read under the caller's
        # own RLS, so a category the caller cannot see is absent for them too.
        found = await db.fetchval(
            "select 1 from public.product_categories where tenant_id = $1 and id = $2",
            tenant.tenant_id,
            filters["product_category_id"],
        )
        if not found:
            raise problem(request, "not_found")
    if filters["project_id"] is not None:
        # Contract §6's row covers project_id exactly as it covers region_id:
        # an id naming no row of this tenant is 404, so a foreign or garbage
        # uuid confirms nothing. Savepoint-guarded for the same reason the
        # narrowing below is — `request_connection` wraps the whole request in
        # one transaction with no implicit savepoints, so a missing relation
        # must be caught inside one or the whole request would abort.
        try:
            async with db.transaction():
                found = await db.fetchval(
                    "select 1 from public.research_project_companies"
                    " where tenant_id = $1 and project_id = $2",
                    tenant.tenant_id,
                    filters["project_id"],
                )
        except asyncpg.UndefinedTableError:
            # Table absent until spec 009 — carried verbatim, exactly as the
            # docstring above records.
            pass
        else:
            if not found:
                raise problem(request, "not_found")


async def _narrow_competitors_for_project(
    request: Request, tenant: TenantContext, filters: dict[str, Any]
) -> dict[str, Any]:
    """Apply the project filter as a NARROWING only (FR-033 / T074, D25).

    A project may reduce the comparison set; it may never add a company the
    caller could not already see, and no access decision consults project
    membership. When a project_id is present we intersect the requested
    competitor_ids with the project's company set; an excluded competitor is
    silently dropped (never an error). If spec 009's membership table does not
    exist yet, we return the filters unchanged — which preserves the "never
    widen / never error" invariants and keeps the filter key in the digest so
    the project-filtered population stays structurally separate (FR-032/T075).

    The lookup runs inside a SAVEPOINT so a missing relation (UndefinedTable,
    asyncpg) does NOT poison the request transaction (request_connection wraps
    the whole request in one tx with no implicit savepoints). Only the
    "relation does not exist" case is swallowed; every other error (timeouts,
    permission failures, bad SQL) propagates.
    """
    project_id = filters.get("project_id")
    if project_id is None:
        return filters
    db = request.state.db
    # spec 009 lands the project->company membership; probe defensively.
    try:
        async with db.transaction():
            rows = await db.fetch(
                """
                select company_id::text
                  from public.research_project_companies
                 where tenant_id = $1 and project_id = $2
                """,
                tenant.tenant_id,
                project_id,
            )
    except asyncpg.UndefinedTableError:
        # Table absent until spec 009 — narrowing is a no-op (never widen).
        return filters
    allowed = {str(r["company_id"]) for r in rows}
    narrowed = [cid for cid in filters["competitor_ids"] if cid in allowed]
    out = dict(filters)
    out["competitor_ids"] = narrowed
    return out


async def _assert_period_valid(
    request: Request, tenant: TenantContext, filters: dict[str, Any]
) -> None:
    """`period_start` must be the first day of the named period (FR-002a).

    `app.analysis_period_bounds` is the authority — it resolves the period in
    the tenant's timezone and raises `P0022` for a date that is not a period
    start. Mapped to `analysis_period_invalid` 422 (contract §6).
    """
    try:
        from datetime import date as _date  # noqa: PLC0415 — keeps the module import-free

        period = _date.fromisoformat(filters["period_start"])
        await request.state.db.fetchval(
            "select app.analysis_period_bounds($1, $2::app.analysis_period_granularity, $3)",
            tenant.tenant_id,
            filters["granularity"],
            period,
        )
    except Exception as exc:  # noqa: BLE001 — only the period refusal is expected here
        code = getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)
        if code == "P0022":
            raise problem(request, "analysis_period_invalid") from exc
        raise


async def _enqueue_recompute(
    request: Request, tenant: TenantContext, view_kind: ViewKind, digest: str
) -> None:
    await request.state.db.execute(
        "select app.enqueue_analysis_recompute($1, $2::app.analysis_view_kind, $3)",
        tenant.tenant_id,
        str(view_kind),
        digest,
    )


async def _serve(
    request: Request,
    response: Response,
    tenant: TenantContext,
    view_kind: ViewKind,
    filters: dict[str, Any],
) -> dict[str, Any]:
    """The shared fresh/stale/computing flow (T036), returning the payload.

    Fresh and stale are served as they stand — a stale figure keeps its values
    and its original `as of` (FR-026); only a question with no prior figure
    answers `computing`. The 5-second inline bound applies to the compute call
    alone and is reset immediately after, because it is `set local` and would
    otherwise apply to the rest of this transaction's statements.
    """
    repo = AnalysisRepository(request.state.db, tenant.tenant_id)
    digest = filter_hash(filters)
    snap = await repo.get(view_kind, digest)
    if snap is None:
        snap = await repo.compute_inline(view_kind, filters)
        await request.state.db.execute("set local statement_timeout = 0")
        if snap is None:
            # The bound did its job: register the recompute and answer
            # `computing` (FR-030). Idempotent by payload hash (T022).
            await _enqueue_recompute(request, tenant, view_kind, digest)
            return {"computing": True, "digest": digest, "filters": filters}
    if snap.state is SnapshotState.COMPUTING:
        # Registered born-stale by a compute in flight or a prior bound: make
        # sure a job exists, then answer the same state.
        await repo.touch_read(snap.snapshot_id)
        await _enqueue_recompute(request, tenant, view_kind, digest)
        return {"computing": True, "digest": digest, "filters": snap.filters}

    await repo.touch_read(snap.snapshot_id)

    # §7: the ETag is the digest plus `computed_at`; a 304 is permitted for a
    # fresh response only.
    if snap.computed_at is not None:
        etag = f'"{digest}-{snap.computed_at.isoformat()}"'
        response.headers["ETag"] = etag
        response.headers["Cache-Control"] = "private, no-store"
        if (
            snap.state is SnapshotState.FRESH
            and request.headers.get("if-none-match") == etag
        ):
            response.status_code = 304
            return {"not_modified": True, "digest": digest, "filters": snap.filters}

    return {
        "snapshot": snap,
        "digest": digest,
        "filters": snap.filters,
        "record_counts": snap.record_counts,
    }


@router.get(
    "/analysis/comparison",
    summary="Unified market comparison",
    # The named 422s this route answers besides `validation_failed`; the
    # document publishes exactly these, never another route's.
    openapi_extra={
        "x-problems": {
            "422": [
                "analysis_granularity_invalid",
                "analysis_period_invalid",
                "comparison_too_many_competitors",
                "comparison_no_competitors",
            ]
        }
    },
)
@contract("stable")
async def comparison(
    request: Request,
    response: Response,
    tenant: Annotated[TenantContext, Depends(_analysis_tenant)],
    granularity: Annotated[str, Query(...)],
    period_start: Annotated[str, Query(...)],
    competitor_ids: Annotated[
        list[str], Query(description="Up to 10; our company is implicit (FR-012)")
    ] = [],
    region_id: Annotated[str | None, Query()] = None,
    product_category_id: Annotated[str | None, Query()] = None,
    project_id: Annotated[str | None, Query()] = None,
) -> ComparisonResponse:
    filters = _parse_filters(
        request,
        competitor_ids=competitor_ids,
        granularity=granularity,
        period_start=period_start,
        region_id=region_id,
        product_category_id=product_category_id,
        project_id=project_id,
        require_competitors=True,
    )
    await _assert_period_valid(request, tenant, filters)
    await _assert_filters_in_tenant(request, tenant, filters)
    filters = await _narrow_competitors_for_project(request, tenant, filters)
    if not filters["competitor_ids"]:
        raise problem(request, "comparison_no_competitors")

    served = await _serve(request, response, tenant, ViewKind.COMPARISON, filters)
    if served.get("not_modified"):
        return Response(status_code=304, headers=dict(response.headers))  # type: ignore[return-value]
    if served.get("computing"):
        return ComparisonResponse(
            state=SnapshotState.COMPUTING,
            computed_at=None,
            stale_since=None,
            filters=served["filters"],
            figures=None,
            unconvertible_prices=0,
        )

    snap = served["snapshot"]
    figures = snap.figures
    prices: dict[str, Any] = figures.get("prices") or {}
    unconvertible = next(
        (int(f["unconvertible"]) for f in prices.values() if "unconvertible" in f), 0
    )
    return ComparisonResponse(
        state=snap.state,
        computed_at=snap.computed_at,
        stale_since=snap.stale_since,
        filters=snap.filters,
        figures=figures,
        record_counts=served["record_counts"],
        unconvertible_prices=unconvertible,
        compute_error=snap.compute_error,
    )


@router.get(
    "/analysis/dashboard/executive",
    summary="The executive KPI set",
    # The Viewer's ninth tile is OMITTED, not nulled (FR-016a, contract §5
    # rule 5). That is `ExecutiveFigures`' own `model_serializer`, which is the
    # hook pydantic-core calls, so the omission survives a declared
    # `response_model` and this route no longer has to hand-dump its body.
    #
    # It was `response_model=None` until C17, and that was the root cause of
    # C17 rather than a detail of it: with no declared model FastAPI published
    # no response schema, so the dashboard's `200` content was `{}`,
    # `contracts/openapi.foundation.json` carried nothing, and
    # `packages/api-client` typed the whole body `unknown`. The backend could
    # then drift from its own frozen contract -- a different KPI set under a
    # different envelope -- with every gate still green and no type, test or
    # client-drift job able to see it.
    response_model=ExecutiveResponse,
    openapi_extra={
        "x-problems": {
            "422": [
                "analysis_granularity_invalid",
                "analysis_period_invalid",
                "comparison_too_many_competitors",
            ]
        }
    },
)
@contract("stable")
async def executive_dashboard(
    request: Request,
    response: Response,
    tenant: Annotated[TenantContext, Depends(_analysis_tenant)],
    granularity: Annotated[str, Query(...)],
    period_start: Annotated[str, Query(...)],
    competitor_ids: Annotated[
        list[str], Query(description="Optional on the dashboard (FR-012)")
    ] = [],
    region_id: Annotated[str | None, Query()] = None,
    product_category_id: Annotated[str | None, Query()] = None,
    project_id: Annotated[str | None, Query()] = None,
) -> ExecutiveResponse:
    filters = _parse_filters(
        request,
        competitor_ids=competitor_ids,
        granularity=granularity,
        period_start=period_start,
        region_id=region_id,
        product_category_id=product_category_id,
        project_id=project_id,
        require_competitors=False,
    )
    await _assert_period_valid(request, tenant, filters)
    await _assert_filters_in_tenant(request, tenant, filters)
    # The project filter narrows here, exactly as on /analysis/comparison
    # (FR-033 / T074, D25): the aggregate never consults project membership, so
    # this intersection is the ONLY narrowing there is. Skipping it would let
    # the dashboard answer a different question than the comparison under the
    # same filter set -- FR-017's no-disagreement rule -- under a digest that
    # still carries project_id, so the wrong population would be cached.
    # Narrowing may empty the set (an optional competitor list on this route),
    # and per FR-033 it never errors: the aggregate answers over the implicit
    # own company alone, and the echoed filters say so.
    filters = await _narrow_competitors_for_project(request, tenant, filters)

    served = await _serve(
        request, response, tenant, ViewKind.EXECUTIVE_DASHBOARD, filters
    )
    if served.get("not_modified"):
        return Response(status_code=304, headers=dict(response.headers))  # type: ignore[return-value]

    # The period every KPI carries (contract §5 rule 1): an object, derived
    # from the filter set, for the same period the figures were computed for.
    period = {
        "granularity": filters["granularity"],
        "period_start": filters["period_start"],
        "label": _period_label(filters["period_start"], filters["granularity"]),
    }

    if served.get("computing"):
        # A question with no prior figure past the inline bound carries NO
        # figures at all -- contract §3: `figures: null`, `computed_at: null`,
        # and the client renders the computing state rather than an empty
        # dashboard (FR-030). This returned a fully nulled KPI set until C17,
        # which read on the wire as nine tiles that had all found nothing --
        # FR-013's *no approved data*, which is a different and false claim.
        return ExecutiveResponse(
            state=SnapshotState.COMPUTING,
            computed_at=None,
            stale_since=None,
            filters=served["filters"],
            figures=None,
        )

    snap = served["snapshot"]
    payload = dict(snap.figures)
    # Envelope fields (contract §3) travel in the aggregate's payload beside
    # the KPIs; they are not KPIs and are lifted out before the set is built.
    record_counts: dict[str, Any] = payload.pop("record_counts", {})
    unconvertible = payload.pop("unconvertible_prices", 0)
    # review_queue is the API's to gate, not the aggregate's (0036 note).
    # FR-016a: a Viewer's dashboard is complete at eight items -- no gap, no
    # placeholder, no disabled tile -- so item 8 is dropped to None here and
    # `ExecutiveFigures`' serializer removes the key entirely.
    review = payload.pop("review_queue", None)
    if tenant.role == "viewer":
        review = None

    def _kpi(key: str) -> dict[str, Any]:
        """One KPI, with the period it covers attached (contract §5 rule 1)."""
        return {**payload[key], "period": period}

    return ExecutiveResponse(
        state=snap.state,
        computed_at=snap.computed_at,
        stale_since=snap.stale_since,
        filters=snap.filters,
        record_counts=record_counts,
        unconvertible_prices=unconvertible,
        # FR-028: a dead-lettered recompute is visible on the figure itself --
        # the dashboard screen renders this beside the last good values, and
        # `_served_freshness` reads the same field to suppress the spinner.
        compute_error=snap.compute_error,
        figures=ExecutiveFigures(
            competitors_tracked=_kpi("competitors_tracked"),
            approved_records_added=_kpi("approved_records_added"),
            own_price_index=_kpi("own_price_index"),
            features_leading=_kpi("features_leading"),
            features_lagging=_kpi("features_lagging"),
            own_share_largest_segment=_kpi("own_share_largest_segment"),
            own_vs_competitor_locations=_kpi("own_vs_competitor_locations"),
            review_queue=ReviewQueueItem(**review) if review else None,
            data_freshness=_served_freshness(snap),
        ),
    )


def _served_freshness(snap: Any) -> dict[str, Any]:
    """FR-016 item 9, derived from the snapshot being SERVED (spec 010 T047).

    The aggregate's stored `data_freshness` cannot be trusted for either half:
    it is computed once, at compute time, so `recomputing` records whatever
    was stale in the tenant at that moment (0043 marks the snapshot itself
    stale before its aggregate runs, so the stored flag was true for every
    dashboard), and `oldest_computed_at` was the oldest snapshot in the whole
    TENANT, across every screen and filter set. Every figure on a dashboard
    comes from this one snapshot, so the oldest figure on the screen is its
    own `computed_at`, and a recomputation is under way exactly when it is
    served stale. A stale snapshot carrying a `compute_error` has had its
    recomputation dead-lettered: the indicator is replaced by the failure
    notice (ui-contract §3), so it is not reported as recomputing.

    Deriving both here, rather than in a new aggregate, also means snapshots
    already stored under the old payload need no purge.
    """
    return {
        "oldest_computed_at": snap.computed_at,
        "recomputing": snap.state == SnapshotState.STALE and not snap.compute_error,
    }


def _period_label(period_start: str, granularity: str) -> str:
    """The human label for the reporting period (e.g. `2026-12`, `2026-Q4`)."""
    if granularity == "month":
        return period_start[:7]
    if granularity == "year":
        return period_start[:4]
    # quarter: the month containing the start decides the quarter.
    month = int(period_start[5:7])
    return f"{period_start[:4]}-Q{(month - 1) // 3 + 1}"

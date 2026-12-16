"""The review routes (spec 005 T020, T027; contracts/http-api.md).

Three operations, all `draft` until their promotion review:

* `POST /reviews/{dimension}/{id}/transition` -- the one lifecycle writer's
  HTTP face. The route validates what is the CALLER's own error (the
  `to_state` vocabulary, the reason a rejection or correction request
  must carry, the dimension being reviewable) and then hands the move to
  `app.transition_record`, which owns the matrix, the role gates and the
  no-self-approval ban. The route's own role gate admits EVERY member
  role, and for one reason: the matrix's resubmission arm names the
  ORIGINAL SUBMITTER with no role qualifier (data-model §7), so a
  submitter demoted to Viewer mid-correction-loop keeps that one arm --
  every other arm refuses a Viewer in the SQL, with the same
  `forbidden` 403 the route gate would have answered.
* `GET /reviews/queue` -- the reviewer-facing read surface over
  `v_review_queue`. **Path correction, 2026-12-15:** the contract table
  said `GET /reviews`, which is spec 004's frozen `reviews` DIMENSION
  (the product-review records list, in the published OpenAPI document and
  the generated client); the queue lives at `/reviews/queue` and the
  contract file records the same correction. Viewer and Field Supervisor
  are refused -- a Field Supervisor's one lifecycle act goes through the
  transition route, not the queue.
* `POST /reviews/bulk-approve` -- a loop over the single-record transition
  per candidate (research R6: never a separate bulk writer). A `submitted`
  candidate is CLAIMED first and then approved: the full lifecycle per
  record (FR-015). **Partial failure is fail-all, by decision:** one
  refusing candidate fails the whole request with that record's own
  problem -- the request is one transaction, so nothing half-approved
  survives and the count the route returns is always the whole truth;
  skip-and-count would bury a refusal (a self-approval, say) inside a
  smaller number the caller has no way to notice.

The error mapping is by SQLSTATE plus call site (the repositories own it;
see `py_core.repositories.reviews`), never by matching a message. The
Field-Supervisor scope question is deliberately NOT invented here:
`app.in_assigned_scope` is spec 008's, so a Field Supervisor's correction
request today arrives as the database's role refusal (42501) and answers
`forbidden` 403 -- pinned by `test_review_roles.py` until that spec wires
the scope model in.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from py_core.domain.market_data import REVIEW_STATES
from py_core.domain.reviews import (
    QUEUE_METHODS,
    REASON_REQUIRED,
    REVIEWERS,
    reviewable_table,
    slug_of,
)
from py_core.repositories.base import RecordNotFound
from py_core.repositories.reviews import (
    InvalidTransition,
    ReviewRepository,
    SelfApprovalForbidden,
)

from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.require_role import require_role
from api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_cursor, iso_z, page_of
from api.problems import problem
from api.schemas.patch_body import openapi_body, read_patch
from api.schemas.reviews import (
    BulkApproveBody,
    BulkApproveResult,
    QueuePage,
    TransitionBody,
    TransitionResult,
)

__all__ = ["router"]

router = APIRouter(tags=["reviews"])

#: A loose query parameter: every filter's VALUE is validated in the route
#: so a bad one is the RFC 9457 `validation_failed` naming its field, not
#: FastAPI's default 422 shape.
_Filter = Annotated[str | None, Query(max_length=64)]

#: The queue and the bulk action are the reviewers' (http-api: Analyst,
#: Admin, Owner; Viewer and Field Supervisor refused).
QueueMember = Annotated[TenantContext, Depends(require_role(*REVIEWERS))]

#: The transition route admits EVERY member role, and the database decides
#: per pair. The matrix's role columns name owner/admin/analyst (plus the
#: Field Supervisor on submitting), but its resubmission arm names the
#: ORIGINAL SUBMITTER with no role qualifier (data-model §7; FR-004: "the
#: original submitter, or any Analyst or Admin") -- a submitter demoted to
#: Viewer mid-correction-loop keeps that one arm, exactly as
#: `app.transition_record` implements it (`v_actor = v_submitter or
#: has_role(reviewers)`). Gating the route to the union of the ROLE
#: columns would have broken the submitter arm for exactly that person.
#: Every other arm refuses a Viewer in the SQL (claim, decide, correct and
#: submit all check roles there), with the same `forbidden` 403 the route
#: gate would have answered -- so admitting the Viewer widens exactly one
#: outcome, and it is the contract's own.
MatrixMember = Annotated[
    TenantContext,
    Depends(require_role("owner", "admin", "analyst", "field_supervisor", "viewer")),
]

#: The ceiling on one bulk request: at most as many candidates as the
#: list cap (200), each costing a claim plus an approval inside ONE
#: request transaction. Unbounded, a tenant with a large AI backlog
#: would drive a request past its own limits and roll back with nothing
#: approved -- the bound keeps every request committable, and the count
#: it returns tells the caller whether to call again (a count at the
#: ceiling means the backlog may have more).
BULK_MAX_PER_REQUEST = 200


def _repo(request: Request, tenant: TenantContext) -> ReviewRepository:
    return ReviewRepository(request.state.db, tenant.tenant_id)


def _map_review_refusals(
    request: Request, exc: Exception, *, table: str, entity_id: UUID, tenant_id: UUID
) -> None:
    """Raise the problem a typed review refusal maps to.

    `RecordNotFound` needs no mapping here: the app's handler renders it
    (and records the probe) exactly as it does for every other miss.
    """
    if isinstance(exc, RecordNotFound):
        raise exc
    if isinstance(exc, InvalidTransition):
        raise problem(request, "invalid_transition") from exc
    if isinstance(exc, SelfApprovalForbidden):
        raise problem(request, "self_approval_forbidden") from exc
    raise exc


#: The refusals each review operation can answer, published into the
#: OpenAPI document by `contract.openapi_document` (the 422 every body
#: validates against is published separately, as everywhere).
_REVIEW_REFUSALS = {
    "403": ["forbidden"],
    "404": ["not_found"],
    "409": ["invalid_transition", "self_approval_forbidden"],
}


@router.post(
    "/reviews/{dimension}/{id}/transition",
    summary="Move one record's review state",
    response_model=TransitionResult,
    openapi_extra={
        **openapi_body(TransitionBody),
        "x-problems": _REVIEW_REFUSALS,
    },
)
@contract("draft")
async def transition_record_route(
    request: Request,
    dimension: str,
    id: UUID,
    tenant: MatrixMember,
) -> dict[str, Any]:
    # An unknown or review-exempt dimension is an unknown path: the same
    # `not_found` every vocabulary miss answers, never a 422 that would
    # confirm the closed set is worth probing.
    table = reviewable_table(dimension)
    if table is None:
        raise problem(request, "not_found")

    body = await read_patch(request, TransitionBody)
    # The reason rules are the caller's own malformed request, refused
    # BEFORE any SQL runs: a rejection without a reason and a correction
    # request without a note are `validation_failed` 422, not the SQL's
    # P0011 (that code stays what its contract says it means: a pair the
    # matrix does not list).
    if body.to_state in REASON_REQUIRED and not (body.reason or "").strip():
        raise problem(
            request,
            "validation_failed",
            errors=[{"field": "reason", "code": "required"}],
        )

    repo = _repo(request, tenant)
    # The tenant-scoped visibility pre-read that keeps an other-tenant id
    # byte-identical with an unknown one (see `require_visible`) -- for
    # every role EXCEPT the Viewer. 0032 narrows a Viewer's base-table
    # reads to approved rows, so for them this read would conflate
    # "pending" with "not yours" and answer 404 for the one arm the
    # matrix guarantees them (resubmitting their own correction, on a
    # pending row). A Viewer therefore reaches the function directly:
    # every arm they may not take is refused there with the same
    # `forbidden` 403 this route would answer, and the one arm they may
    # take is the contract's own. The asymmetry is recorded, not hidden:
    # it takes a VIEWER-only membership to see the function's
    # cross-tenant 403 where writers see the byte-identical 404, and
    # closing it needs a pending-readable surface for submitters, which
    # 0032's successor or spec 008 owns.
    if tenant.role != "viewer":
        await repo.require_visible(table, id)
    try:
        await repo.transition(table, id, body.to_state, body.reason)
    except Exception as exc:  # noqa: BLE001 -- narrowed below, re-raised
        _map_review_refusals(
            request, exc, table=table, entity_id=id, tenant_id=tenant.tenant_id
        )
    return {"review_state": body.to_state}


@router.get(
    "/reviews/queue",
    summary="The review queue",
    response_model=QueuePage,
    openapi_extra={"x-problems": {"403": ["forbidden"]}},
)
@contract("draft")
async def review_queue(
    request: Request,
    tenant: QueueMember,
    state: _Filter = None,
    dimension: _Filter = None,
    confidence_min: _Filter = None,
    method: _Filter = None,
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> dict[str, Any]:
    # The four filters are validated here rather than typed as Literal
    # params so a bad value is the RFC 9457 `validation_failed` naming its
    # field -- the same shape every other refusal takes.
    state_arg: str | None = None
    if state is not None:
        if state not in REVIEW_STATES:
            raise problem(
                request,
                "validation_failed",
                errors=[{"field": "state", "code": "invalid"}],
            )
        state_arg = state

    dimension_arg: str | None = None
    if dimension is not None:
        # `reviewable_table` also refuses `fx-rates` (review-exempt): the
        # queue has no such dimension to filter by.
        table = reviewable_table(dimension)
        if table is None:
            raise problem(
                request,
                "validation_failed",
                errors=[{"field": "dimension", "code": "invalid"}],
            )
        dimension_arg = table

    floor: Decimal | None = None
    if confidence_min is not None:
        try:
            floor = Decimal(confidence_min)
        except InvalidOperation:
            floor = None
        # `Decimal()` happily parses NaN and the infinities, and comparing
        # either raises InvalidOperation OUTSIDE this handler's try -- the
        # `or` chain short-circuits on `is_finite()`, so the range
        # comparison only ever sees a finite value. A non-finite floor is a
        # bad VALUE, answered like any other.
        if (
            floor is None
            or not floor.is_finite()
            or not (Decimal(0) <= floor <= Decimal(1))
        ):
            raise problem(
                request,
                "validation_failed",
                errors=[{"field": "confidence_min", "code": "invalid"}],
            )

    method_arg: str | None = None
    if method is not None:
        if method not in QUEUE_METHODS:
            raise problem(
                request,
                "validation_failed",
                errors=[{"field": "method", "code": "invalid"}],
            )
        method_arg = method

    after = decode_cursor(request, cursor) if cursor is not None else None
    rows = await _repo(request, tenant).queue(
        state=state_arg,
        entity_type=dimension_arg,
        confidence_min=floor,
        method=method_arg,
        after=after,
        limit=limit,
    )
    items, next_cursor = page_of(
        rows,
        limit,
        key=lambda r: r["created_at"],
        row_id=lambda r: r["entity_id"],
    )
    return {
        "items": [_queue_item(row) for row in items],
        "next_cursor": next_cursor,
    }


def _queue_item(row: Any) -> dict[str, Any]:
    """One queue row as the response item: the API's dimension slug, the
    confidence as a fixed-point string, timestamps as ISO-Z."""
    return {
        "dimension": slug_of(row["entity_type"]) or row["entity_type"],
        "id": row["entity_id"],
        "state": row["state"],
        "method": row["method"],
        "confidence": (
            None if row["confidence"] is None else format(row["confidence"], "f")
        ),
        "source_locator": row["source_locator"],
        "created_at": iso_z(row["created_at"]),
        "updated_at": iso_z(row["updated_at"]),
        "submitted_by": None
        if row["submitted_by"] is None
        else str(row["submitted_by"]),
        "submitted_at": iso_z(row["submitted_at"]),
    }


@router.post(
    "/reviews/bulk-approve",
    summary="Bulk-approve AI records by confidence",
    response_model=BulkApproveResult,
    openapi_extra={
        **openapi_body(BulkApproveBody),
        "x-problems": _REVIEW_REFUSALS,
    },
)
@contract("draft")
async def bulk_approve(request: Request, tenant: QueueMember) -> dict[str, Any]:
    """A loop over the single-record transition per candidate (R6), bounded.

    **Fail-all, on the request transaction's own boundary:** any refusal or
    miss below RAISES out of the handler, the app's 4xx handling turns it
    into a refusal response INSIDE `call_next`, and the middleware rolls
    the request transaction back on every 4xx -- so a candidate that
    refuses after earlier candidates approved still leaves NOTHING
    approved (proven by the poison test: the stranger's record is back at
    `submitted` afterwards). No partial success can commit.

    **Dormant until spec 006:** `tg_*_method_manual_only` (0015, BEFORE
    INSERT OR UPDATE, no definer exemption) refuses any non-manual write,
    and no supported path can create an AI row while it stands -- so on
    today's schema this route answers `{"approved": 0}` and the tests
    bracket the trigger like pgTAP 460 does. Dropping the guard (with the
    tenant-matched `uploads` FK that makes `ai` provenance verifiable) is
    spec 006's migration, and only then does a real backlog exist.

    **Bounded per request:** the selection is capped at
    `BULK_MAX_PER_REQUEST` (the list cap), so one request's transaction
    stays inside the request budget whatever the backlog; a count at the
    ceiling tells the caller to call again.
    """
    body = await read_patch(request, BulkApproveBody)
    table = reviewable_table(body.dimension)
    if table is None:
        # An unknown dimension, and the review-exempt one, answer what an
        # unknown path answers.
        raise problem(request, "not_found")

    repo = _repo(request, tenant)
    # The candidates: AI records at or above the floor, pending and
    # decidable. `table` is a registry value (never caller text), so the
    # repository's interpolation is over the same checked vocabulary every
    # other SQL builder here uses. The selection LOCKS the rows it reads
    # (FOR UPDATE) so a candidate cannot have its confidence lowered below
    # the floor, or its state moved, between the selection here and the
    # transition below -- Read Committed alone would not guarantee that.
    candidates = await repo.bulk_candidates(
        table, body.confidence_min, limit=BULK_MAX_PER_REQUEST
    )

    approved = 0
    for row in candidates:
        # The full lifecycle per record (FR-015): a submitted candidate is
        # claimed first -- the matrix allows the decision only from
        # under_review -- through the same single-record writer.
        if row["state"] == "submitted":
            try:
                await repo.transition(table, row["id"], "under_review")
            except Exception as exc:  # noqa: BLE001 -- narrowed, re-raised
                _map_review_refusals(
                    request,
                    exc,
                    table=table,
                    entity_id=row["id"],
                    tenant_id=tenant.tenant_id,
                )
        try:
            await repo.transition(table, row["id"], "approved")
        except Exception as exc:  # noqa: BLE001 -- narrowed, re-raised
            _map_review_refusals(
                request,
                exc,
                table=table,
                entity_id=row["id"],
                tenant_id=tenant.tenant_id,
            )
        approved += 1

    # Fail-all: a refusal above raised, and the request transaction rolls
    # back every approval this loop had written -- the count is the truth.
    return {"approved": approved}

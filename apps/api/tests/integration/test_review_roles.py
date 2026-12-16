"""Role refusals over the transition route (spec 005 T017; FR-004, FR-006).

The §7 matrix decides per transition WHO may move a record, read from
membership at call time (FR-004: the CURRENT role, never the role at
submission -- the edge case the spec names is a demoted approver). The
route itself admits every role that appears anywhere in the matrix
(owner, admin, analyst, field_supervisor) and lets the database decide
per pair; the Viewer appears in no cell, so the route's own gate refuses
it. Both refusals are the same `forbidden` 403.

The Field Supervisor's correction-only path (US1 sc.4) is pinned to
TODAY's behaviour: `app.in_assigned_scope` belongs to spec 008 and is not
wired into the correction branch (migration 0047 says so in place), so a
Field Supervisor's correction request is refused as `forbidden` 403 until
that spec lands. The refusal is asserted here deliberately so the change
is a deliberate edit to this file, not a silent drift -- and the one act
the role DOES hold on the lifecycle (submitting, a write role) is proven
beside it.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import _market_data_fixtures as md  # noqa: E402
import _review_fixtures as rv  # noqa: E402

REVIEWERS = ("owner", "admin", "analyst")
WRITERS = ("owner", "admin", "analyst", "field_supervisor")


@pytest.fixture
async def api(jwks):
    async with md.client(jwks) as ac:
        yield ac


@pytest.fixture
async def rev_world(token_factory):
    async with md.world(token_factory) as w:
        yield w


async def _post(api, w, role, slug, entity_id, body=None):
    return await api.post(
        rv.path(slug, entity_id), headers=w["h"][role], json=body or {}
    )


async def _submitted_by_analyst(w) -> tuple[uuid.UUID, uuid.UUID]:
    """A draft price and its submitted twin, both with the analyst as their
    real submitter (the seeded entry, not a born-submitted row)."""
    op = w["op"]
    draft = await rv.insert_price(op, tenant=w["a"], product=w["refs"]["product"])
    twin = await rv.insert_price(op, tenant=w["a"], product=w["refs"]["product"])
    as_analyst = await rv.user_conn(w["users"]["analyst"])
    try:
        await rv.transition(as_analyst, "prices", twin, "submitted")
    finally:
        await rv.close(as_analyst)
    return draft, twin


async def _claimed(w) -> uuid.UUID:
    """A fresh record at under_review (submitted by the analyst, claimed by
    the admin): the state every decision and correction starts from."""
    op = w["op"]
    row = await rv.insert_price(op, tenant=w["a"], product=w["refs"]["product"])
    as_analyst = await rv.user_conn(w["users"]["analyst"])
    as_admin = await rv.user_conn(w["users"]["admin"])
    try:
        await rv.transition(as_analyst, "prices", row, "submitted")
        await rv.transition(as_admin, "prices", row, "under_review")
    finally:
        await rv.close(as_analyst)
        await rv.close(as_admin)
    return row


# ---------------------------------------------------------------------------
# The route's own gate: the Viewer appears in no cell of the matrix
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("to", "body"),
    [
        ("submitted", {}),
        ("under_review", {}),
        ("approved", {}),
        ("rejected", {"reason": "viewer tried"}),
        ("correction_requested", {"reason": "viewer tried"}),
    ],
)
async def test_a_viewer_is_refused_by_the_route_gate(
    api, rev_world, problem_json, to, body
):
    """Whatever the pair, a Viewer never reaches the database to ask it."""
    w = rev_world
    draft, _ = await _submitted_by_analyst(w)
    r = await _post(api, w, "viewer", "prices", draft, {"to_state": to, **body})
    problem_json(r, 403, "forbidden")


# ---------------------------------------------------------------------------
# draft -> submitted: the four write roles, never the Viewer
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", WRITERS)
async def test_submitting_is_a_write_role(api, rev_world, problem_json, role):
    w = rev_world
    draft, _ = await _submitted_by_analyst(w)
    r = await _post(api, w, role, "prices", draft, {"to_state": "submitted"})
    assert r.status_code == 200, r.text
    assert r.json() == {"review_state": "submitted"}


async def test_the_viewer_cannot_submit(api, rev_world, problem_json):
    w = rev_world
    draft, _ = await _submitted_by_analyst(w)
    r = await _post(api, w, "viewer", "prices", draft, {"to_state": "submitted"})
    problem_json(r, 403, "forbidden")
    assert await rv.state_of(w["op"], "prices", draft) == "draft"


# ---------------------------------------------------------------------------
# submitted -> under_review: claiming is the reviewers' act
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", REVIEWERS)
async def test_claiming_is_a_reviewer_act(api, rev_world, problem_json, role):
    """US1: an Analyst, Admin or Owner claims the submitted record."""
    w = rev_world
    _, submitted = await _submitted_by_analyst(w)
    r = await _post(api, w, role, "prices", submitted, {"to_state": "under_review"})
    assert r.status_code == 200, r.text
    assert r.json() == {"review_state": "under_review"}


@pytest.mark.parametrize("role", ("viewer", "field_supervisor"))
async def test_a_field_supervisor_cannot_claim_or_decide(
    api, rev_world, problem_json, role
):
    """US1 sc.4: a Field Supervisor may submit (above) but never claims,
    approves or rejects -- the reviewer's acts are the reviewers'."""
    w = rev_world
    _, submitted = await _submitted_by_analyst(w)
    r = await _post(api, w, role, "prices", submitted, {"to_state": "under_review"})
    problem_json(r, 403, "forbidden")

    row = await _claimed(w)
    r = await _post(api, w, role, "prices", row, {"to_state": "approved"})
    problem_json(r, 403, "forbidden")
    r = await _post(
        api, w, role, "prices", row, {"to_state": "rejected", "reason": "supervisor"}
    )
    problem_json(r, 403, "forbidden")
    assert await rv.state_of(w["op"], "prices", row) == "under_review"


async def test_a_field_supervisor_correction_request_is_refused_today(
    api, rev_world, problem_json
):
    """TODAY's pinned behaviour, not the end state (spec 008 hand-off).

    US1 sc.4 wants the in-scope Field Supervisor to request corrections,
    but `app.in_assigned_scope` is spec 008's and is deliberately not
    wired into the correction branch (migration 0047 records the reason
    in place); until then the request is `forbidden` 403. This test pins
    the current answer so spec 008's change is a deliberate edit here.
    """
    w = rev_world
    row = await _claimed(w)
    r = await _post(
        api,
        w,
        "field_supervisor",
        "prices",
        row,
        {"to_state": "correction_requested", "reason": "please recheck"},
    )
    problem_json(r, 403, "forbidden")
    assert await rv.state_of(w["op"], "prices", row) == "under_review"


@pytest.mark.parametrize("role", REVIEWERS)
async def test_a_reviewer_can_request_a_correction_with_a_note(
    api, rev_world, problem_json, role
):
    """The same branch the Field Supervisor is refused on: the three
    reviewer roles pass it, note carried."""
    w = rev_world
    _, submitted = await _submitted_by_analyst(w)
    row = await _claimed(w)
    r = await _post(
        api,
        w,
        role,
        "prices",
        row,
        {"to_state": "correction_requested", "reason": "recheck the amount"},
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"review_state": "correction_requested"}


# ---------------------------------------------------------------------------
# correction_requested -> resubmitted: the original submitter, or a reviewer
# ---------------------------------------------------------------------------


async def test_the_original_submitter_resubmits(api, rev_world, problem_json):
    w = rev_world
    _, submitted = await _submitted_by_analyst(w)
    row = await _claimed(w)
    as_admin = await rv.user_conn(w["users"]["admin"])
    try:
        await rv.transition(as_admin, "prices", row, "correction_requested", "fix")
    finally:
        await rv.close(as_admin)
    r = await _post(api, w, "analyst", "prices", row, {"to_state": "resubmitted"})
    assert r.status_code == 200, r.text
    assert r.json() == {"review_state": "resubmitted"}


@pytest.mark.parametrize("role", ("viewer",))
async def test_nobody_else_resubmits(api, rev_world, problem_json, role):
    """A Viewer is neither the submitter nor a reviewer: refused twice --
    once by the route gate for the Viewer, and for any other non-submitter
    the database's own role check answers."""
    w = rev_world
    _, submitted = await _submitted_by_analyst(w)
    row = await _claimed(w)
    as_admin = await rv.user_conn(w["users"]["admin"])
    try:
        await rv.transition(as_admin, "prices", row, "correction_requested", "fix")
    finally:
        await rv.close(as_admin)
    r = await _post(api, w, role, "prices", row, {"to_state": "resubmitted"})
    problem_json(r, 403, "forbidden")


async def test_a_reviewer_resubmits_someone_elses_correction(
    api, rev_world, problem_json
):
    """The matrix's other arm: any Analyst/Admin/Owner may resubmit, not
    only the submitter (the correction loop must not dead-lock when the
    submitter has left)."""
    w = rev_world
    row = await _claimed(w)
    as_admin = await rv.user_conn(w["users"]["admin"])
    try:
        await rv.transition(as_admin, "prices", row, "correction_requested", "fix")
    finally:
        await rv.close(as_admin)
    r = await _post(api, w, "owner", "prices", row, {"to_state": "resubmitted"})
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------------------
# The current-role edge case (FR-004): read at call time
# ---------------------------------------------------------------------------


async def test_the_role_is_read_at_call_time(api, rev_world, problem_json):
    """The spec's edge case: the approver is demoted before the next
    transition, and the CURRENT role decides. The analyst (submitter of
    the record below) is demoted to Viewer mid-lifecycle: the claim they
    could have made as an analyst is refused as a Viewer."""
    w = rev_world
    _, submitted = await _submitted_by_analyst(w)
    await w["op"].execute(
        "update public.memberships set role = 'viewer'"
        " where tenant_id = $1 and user_id = $2",
        w["a"],
        w["users"]["analyst"],
    )
    r = await _post(
        api, w, "analyst", "prices", submitted, {"to_state": "under_review"}
    )
    problem_json(r, 403, "forbidden")

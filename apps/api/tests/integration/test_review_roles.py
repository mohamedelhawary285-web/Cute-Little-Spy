"""Role refusals over the transition route (spec 005 T017; FR-004, FR-006).

The §7 matrix decides per transition WHO may move a record, read from
membership at call time (FR-004: the CURRENT role, never the role at
submission -- the edge case the spec names is a demoted approver). The
route itself admits every role that appears anywhere in the matrix
(owner, admin, analyst, field_supervisor) and lets the database decide
per pair; the Viewer appears in no cell, so the route's own gate refuses
it. Both refusals are the same `forbidden` 403.

Since ADR 0020 (migration 0074) a Field Supervisor does not see a record of
somebody else before it is approved, so every step on one answers the
`not_found` 404 an unknown id does. Their own records, which enter review as
`submitted`, are `test_supervisor_scope.py`'s. Asking for a correction on
someone else's record (US1 sc.4) stays with spec 008.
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
WRITERS = REVIEWERS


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


#: Every LEGAL arm of the matrix, as a non-submitter Viewer would ask it:
#: each is refused by the DATABASE's own role check (`forbidden` 403, the
#: same answer the route gate would have given), while the illegal pairs
#: keep their `invalid_transition` 409 for every role alike (T016's
#: table-driven sweep holds that half).
VIEWER_ARMS = [
    ("draft", "submitted", {}),
    ("submitted", "under_review", {}),
    ("under_review", "correction_requested", {"reason": "a note"}),
    ("under_review", "approved", {}),
    ("under_review", "rejected", {"reason": "why not"}),
    ("correction_requested", "resubmitted", {}),
]


async def _at(w, state: str) -> uuid.UUID:
    """One `prices` record AT `state`, submitted by tenant A's analyst and
    moved on by legitimate actors -- a record a non-submitter Viewer may
    then ask about. A record born `draft` is never moved: its submitter is
    nobody until the transition that submits it."""
    op = w["op"]
    row = await rv.insert_price(op, tenant=w["a"], product=w["refs"]["product"])
    if state == "draft":
        return row
    as_analyst = await rv.user_conn(w["users"]["analyst"])
    as_admin = await rv.user_conn(w["users"]["admin"])
    try:
        await rv.transition(as_analyst, "prices", row, "submitted")
        if state in ("under_review", "correction_requested"):
            await rv.transition(as_admin, "prices", row, "under_review")
        if state == "correction_requested":
            await rv.transition(
                as_admin, "prices", row, "correction_requested", "recheck the amount"
            )
    finally:
        await rv.close(as_analyst)
        await rv.close(as_admin)
    return row


@pytest.mark.parametrize(("frm", "to", "body"), VIEWER_ARMS)
async def test_a_viewer_is_refused_by_the_database_not_the_route(
    api, rev_world, problem_json, frm, to, body
):
    """FR-004 traced end to end (the CodeRabbit #4 question): the route gate
    admits EVERY member role -- the matrix's resubmission arm names the
    ORIGINAL SUBMITTER with no role qualifier, so a demoted submitter keeps
    that arm -- and the DATABASE refuses a Viewer on every legal arm here,
    with the same `forbidden` 403 the route gate would have answered. The
    state is unchanged after each refusal.
    """
    w = rev_world
    row = await _at(w, frm)
    r = await _post(api, w, "viewer", "prices", row, {"to_state": to, **body})
    problem_json(r, 403, "forbidden")
    assert await rv.state_of(w["op"], "prices", row) == frm


async def test_a_submitter_demoted_to_viewer_keeps_the_resubmission_arm(
    api, rev_world, problem_json
):
    """The matrix's submitter arm, role-agnostic BY DESIGN (data-model §7;
    FR-004): the analyst submits, an admin requests a correction, the
    analyst is demoted to Viewer -- and their resubmission still goes
    through, because `app.transition_record` allows the original
    submitter whatever their current role. Their attempt to then DECIDE
    on the record is refused by the role check (the current role decides,
    the spec's own edge-case rule) before the self-approval ban would
    even be consulted -- a Viewer-resubmitter is no more a reviewer than
    any other Viewer.
    """
    w = rev_world
    row = await _claimed(w)
    as_admin = await rv.user_conn(w["users"]["admin"])
    try:
        await rv.transition(
            as_admin, "prices", row, "correction_requested", "recheck the amount"
        )
    finally:
        await rv.close(as_admin)

    # Demoted mid-correction-loop.
    await w["op"].execute(
        "update public.memberships set role = 'viewer'"
        " where tenant_id = $1 and user_id = $2",
        w["a"],
        w["users"]["analyst"],
    )
    r = await _post(api, w, "analyst", "prices", row, {"to_state": "resubmitted"})
    assert r.status_code == 200, r.text
    assert r.json() == {"review_state": "resubmitted"}

    # The resubmitter's own decision attempt is refused -- and the CURRENT
    # role decides which refusal speaks (the spec's own edge-case rule):
    # the role check comes first in the function, so a Viewer-resubmitter
    # is refused by it (`forbidden` 403) before the self-approval ban the
    # same person would have drawn as an Analyst. Both refuse the same
    # outcome; only the voice differs, and the voice belongs to the
    # current role.
    r = await _post(api, w, "analyst", "prices", row, {"to_state": "approved"})
    problem_json(r, 403, "forbidden")


# ---------------------------------------------------------------------------
# draft -> submitted: the three editor roles
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", WRITERS)
async def test_submitting_is_a_write_role(api, rev_world, problem_json, role):
    w = rev_world
    draft, _ = await _submitted_by_analyst(w)
    r = await _post(api, w, role, "prices", draft, {"to_state": "submitted"})
    assert r.status_code == 200, r.text
    assert r.json() == {"review_state": "submitted"}


async def test_a_field_supervisor_cannot_submit_an_editors_draft(
    api, rev_world, problem_json
):
    w = rev_world
    draft, _ = await _submitted_by_analyst(w)
    r = await _post(
        api, w, "field_supervisor", "prices", draft, {"to_state": "submitted"}
    )
    problem_json(r, 404, "not_found")
    assert await rv.state_of(w["op"], "prices", draft) == "draft"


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


@pytest.mark.parametrize(
    ("role", "answer"),
    (("viewer", (403, "forbidden")), ("field_supervisor", (404, "not_found"))),
)
async def test_the_other_roles_cannot_claim_or_decide(
    api, rev_world, problem_json, role, answer
):
    """US1 sc.4: claiming, approving and rejecting are the reviewers'. A Field
    Supervisor's own record, which they do see, is in test_supervisor_scope."""
    w = rev_world
    _, submitted = await _submitted_by_analyst(w)
    r = await _post(api, w, role, "prices", submitted, {"to_state": "under_review"})
    problem_json(r, *answer)

    row = await _claimed(w)
    r = await _post(api, w, role, "prices", row, {"to_state": "approved"})
    problem_json(r, *answer)
    r = await _post(
        api, w, role, "prices", row, {"to_state": "rejected", "reason": "supervisor"}
    )
    problem_json(r, *answer)
    assert await rv.state_of(w["op"], "prices", row) == "under_review"


async def test_a_field_supervisor_correction_request_is_refused_today(
    api, rev_world, problem_json
):
    """TODAY's pinned behaviour, not the end state (spec 008 hand-off).

    US1 sc.4 wants the in-scope Field Supervisor to request corrections.
    ADR 0020 leaves that to spec 008; until then the record is not theirs
    to see. This test pins the answer so that change is a deliberate edit.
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
    problem_json(r, 404, "not_found")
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


async def test_a_viewer_sees_the_same_404_for_a_cross_tenant_id(
    api, rev_world, problem_json
):
    """The Viewer is the one role with no visibility pre-read, so this is the
    only path that reaches `app.transition_record` with a foreign id. Since
    0056 it answers P0002, mapped to the same 404 as an unminted uuid -- status,
    content type and body bytes, under one X-Request-Id so `instance` matches.
    """
    w = rev_world
    foreign = w["b_refs"]["company"]
    headers = {**w["h"]["viewer"], "X-Request-Id": f"rv-viewer-{uuid.uuid4()}"}

    async def send(entity_id) -> object:
        return await api.post(
            rv.path("companies", entity_id),
            headers=headers,
            json={"to_state": "submitted"},
        )

    cross, blind = await send(foreign), await send(uuid.uuid4())
    problem_json(cross, 404, "not_found", must_not_contain=[str(w["b"]), str(foreign)])
    assert (cross.status_code, cross.headers.get("content-type"), cross.content) == (
        blind.status_code,
        blind.headers.get("content-type"),
        blind.content,
    )
    assert await rv.state_of(w["op"], "companies", foreign) == "approved"

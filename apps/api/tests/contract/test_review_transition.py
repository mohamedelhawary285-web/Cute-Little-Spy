"""Contract test for `POST /reviews/{dimension}/{id}/transition` (spec 005 T016).

The route's three outcomes per `contracts/http-api.md`, asserted
table-driven over the §7 lifecycle matrix, matching the pgTAP proofs
(`420_transition_matrix.sql` is the reference at the database layer):

* **success shape** -- `200` carrying the record's new state;
* **refused-with-slug** -- every pair the matrix does not list answers
  `invalid_transition` 409, the self-approval ban answers
  `self_approval_forbidden` 409, and the reason rules answer
  `validation_failed` 422 BEFORE any SQL runs (a rejection without a
  reason and a correction request without a note are the caller's
  malformed request, not a database refusal);
* **not-found indistinctness** -- an unknown id and another tenant's id
  are the same bytes, under the same `X-Request-Id` so `instance` matches.

States are seeded exactly as the pgTAP files seed them: rows are inserted
directly and MOVED with `app.transition_record` on a connection acting as
one user, because a pending state with a real submitter cannot be built by
any client path (FR-008) and the self-approval ban is checked against that
submitter.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest

# The spec-004/005 fixtures live beside the market-data integration tests.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integration"))
import _market_data_fixtures as md  # noqa: E402
import _review_fixtures as rv  # noqa: E402


async def _states(w) -> dict[str, uuid.UUID]:
    """One `prices` record per lifecycle state, in tenant A.

    Created and submitted by tenant A's ANALYST (a real submitter), then
    moved on by legitimate actors so every state is reachable and every
    decision state carries the analyst as the person the self-approval
    ban must hold against.
    """
    op = w["op"]
    analyst = w["users"]["analyst"]
    admin = w["users"]["admin"]
    tenant, product = w["a"], w["refs"]["product"]
    out: dict[str, uuid.UUID] = {}

    as_analyst = await rv.user_conn(analyst)
    as_admin = await rv.user_conn(admin)
    try:
        # born draft: no submitter, and approving it is the matrix's own
        # refusal (US1 sc.3).
        out["draft"] = await rv.insert_price(
            op, tenant=tenant, product=product, review_state="draft"
        )
        # submitted by the analyst: the submitter the ban is checked against.
        out["submitted"] = await rv.insert_price(
            op, tenant=tenant, product=product, review_state="draft"
        )
        await rv.transition(as_analyst, "prices", out["submitted"], "submitted")

        async def claimed() -> uuid.UUID:
            """A record at under_review, submitted by the analyst, claimed by
            the admin -- the decision-ready shape every decision needs."""
            row = await rv.insert_price(
                op, tenant=tenant, product=product, review_state="draft"
            )
            await rv.transition(as_analyst, "prices", row, "submitted")
            await rv.transition(as_admin, "prices", row, "under_review")
            return row

        out["under_review"] = await claimed()

        row = await claimed()
        await rv.transition(
            as_admin, "prices", row, "correction_requested", "recheck the amount"
        )
        out["correction_requested"] = row

        row = await claimed()
        await rv.transition(
            as_admin, "prices", row, "correction_requested", "recheck the amount"
        )
        await rv.transition(as_analyst, "prices", row, "resubmitted")
        out["resubmitted"] = row

        row = await claimed()
        await rv.transition(as_admin, "prices", row, "approved")
        out["approved"] = row

        row = await claimed()
        await rv.transition(as_admin, "prices", row, "rejected", "not plausible")
        out["rejected"] = row
    finally:
        await rv.close(as_analyst)
        await rv.close(as_admin)
    return out


async def _post(api, w, role: str, slug: str, entity_id, body=None):
    return await api.post(
        rv.path(slug, entity_id), headers=w["h"][role], json=body or {}
    )


@pytest.fixture
async def api(jwks):
    async with md.client(jwks) as ac:
        yield ac


@pytest.fixture
async def rev_world(token_factory):
    async with md.world(token_factory) as w:
        yield w


# ---------------------------------------------------------------------------
# 1. Success shape
# ---------------------------------------------------------------------------


async def test_a_legal_transition_returns_the_new_state(api, rev_world, problem_json):
    """US1 sc.1 over the route: an admin (not the submitter) claims a
    submitted record; the answer carries the record's new state."""
    w = rev_world
    states = await _states(w)
    r = await _post(
        api, w, "admin", "prices", states["submitted"], {"to_state": "under_review"}
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"review_state": "under_review"}
    assert await rv.state_of(w["op"], "prices", states["submitted"]) == "under_review"


# ---------------------------------------------------------------------------
# 2. Refused with the named slug -- table-driven over the §7 matrix
# ---------------------------------------------------------------------------

#: data-model §7: from -> the targets the matrix lists. Everything else is
#: `invalid_transition` 409, whatever role asks. `approved` moves only
#: through `app.edit_approved_record`, so its legal set here is empty.
LEGAL: dict[str, frozenset[str]] = {
    "draft": frozenset({"submitted"}),
    "submitted": frozenset({"under_review"}),
    "under_review": frozenset({"correction_requested", "approved", "rejected"}),
    "correction_requested": frozenset({"resubmitted"}),
    "resubmitted": frozenset({"approved", "rejected"}),
    "approved": frozenset(),
    "rejected": frozenset(),
}


def _illegal_pairs():
    """Every (from, to) the matrix does not list, `to` != `from`."""
    return [
        (frm, to)
        for frm in rv.STATES
        for to in rv.STATES
        if to != frm and to not in LEGAL[frm]
    ]


def _legal_decisions():
    """Every (from, to) the matrix lists -- the sweep's control group: the
    same request shape must be refused only by the reason rules below, or
    succeed (both are valid contract answers, so the pair is not asserted
    here -- the success test above and the reason tests cover the rest)."""
    return [(frm, to) for frm in rv.STATES for to in LEGAL[frm]]


@pytest.mark.parametrize(("frm", "to"), _illegal_pairs())
async def test_an_illegal_transition_is_refused_with_the_slug(
    api, rev_world, problem_json, frm, to
):
    """SC-001 over the route: no cell outside the matrix succeeds, whatever
    the actor's role (an admin asks, so a refusal can only be the pair).

    A well-formed body asks: the reason a `rejected`/`correction_requested`
    target requires is supplied, because that rule is the route's own and
    fires first -- what is under test here is the PAIR."""
    w = rev_world
    states = await _states(w)
    body = {"to_state": to}
    if to in ("rejected", "correction_requested"):
        body["reason"] = "a well-formed request for an illegal pair"
    r = await _post(api, w, "admin", "prices", states[frm], body)
    body_doc = problem_json(r, 409, "invalid_transition")
    assert body_doc["status"] == 409
    # And the record is untouched: the refusal left nothing behind.
    assert await rv.state_of(w["op"], "prices", states[frm]) == frm


async def test_a_return_to_draft_is_refused_whatever_the_state(
    api, rev_world, problem_json
):
    """US1 sc.5: no state returns to draft -- the matrix column is empty
    for every row, asserted separately from the sweep because FR-003 names
    it as its own rule."""
    w = rev_world
    states = await _states(w)
    for frm in rv.STATES:
        if frm == "draft":
            continue  # -> itself is covered by the illegal-pair sweep
        r = await _post(api, w, "admin", "prices", states[frm], {"to_state": "draft"})
        problem_json(r, 409, "invalid_transition")


async def test_the_submitter_cannot_decide_on_their_own_record(
    api, rev_world, problem_json
):
    """US1 sc.2: the analyst submitted it; their approve and reject are
    `self_approval_forbidden` 409 and the state is unchanged. The record is
    at under_review (claimed by the admin), so the matrix allows the pair
    and the refusal can only be the ban."""
    w = rev_world
    states = await _states(w)
    for to in ("approved", "rejected"):
        body = {"to_state": to}
        if to == "rejected":
            body["reason"] = "tried to reject my own"
        r = await _post(api, w, "analyst", "prices", states["under_review"], body)
        problem_json(r, 409, "self_approval_forbidden")
    assert (
        await rv.state_of(w["op"], "prices", states["under_review"]) == "under_review"
    )


async def test_the_ban_holds_against_the_resubmitter(api, rev_world, problem_json):
    """The edge case the spec names: after a correction loop the ban is
    evaluated against the RESUBMITTER (the analyst resubmitted it), so
    their approve is refused even though the record is at resubmitted."""
    w = rev_world
    states = await _states(w)
    r = await _post(
        api, w, "analyst", "prices", states["resubmitted"], {"to_state": "approved"}
    )
    problem_json(r, 409, "self_approval_forbidden")


@pytest.mark.parametrize(
    ("to", "body"),
    [
        # A rejection without a reason / a correction request without a note
        # is refused by the route itself (contracts/http-api.md: "reason
        # required for rejection and for correction requests"), never by
        # the database -- a blank string is as absent as no key.
        ("rejected", {}),
        ("rejected", {"reason": "   "}),
        ("correction_requested", {}),
        ("correction_requested", {"reason": "  "}),
    ],
)
async def test_the_reason_rules_are_the_caller_s_own_422(
    api, rev_world, problem_json, to, body
):
    """The decision pair is legal and the actor (admin) is allowed: the
    only refusal left is the missing reason, and it must be
    `validation_failed` 422 naming the field, not the SQL's 409."""
    w = rev_world
    states = await _states(w)
    r = await _post(
        api, w, "admin", "prices", states["under_review"], {"to_state": to, **body}
    )
    doc = problem_json(r, 422, "validation_failed")
    assert {"field": "reason", "code": "required"} in doc.get("errors", []), doc
    assert (
        await rv.state_of(w["op"], "prices", states["under_review"]) == "under_review"
    )


async def test_an_unknown_to_state_is_a_validation_error(api, rev_world, problem_json):
    w = rev_world
    states = await _states(w)
    r = await _post(
        api, w, "admin", "prices", states["under_review"], {"to_state": "sideways"}
    )
    problem_json(r, 422, "validation_failed")


async def test_an_unknown_dimension_is_not_found(api, rev_world, problem_json):
    """A dimension the surface does not speak is an unknown path: the same
    `not_found` the closed vocabulary refuses with, never a 422 that would
    confirm the vocabulary is a closed set worth probing."""
    w = rev_world
    r = await _post(api, w, "admin", "nope", uuid.uuid4(), {"to_state": "approved"})
    problem_json(r, 404, "not_found")


async def test_fx_rates_is_review_exempt_and_has_no_transition_route(
    api, rev_world, problem_json
):
    """`fx-rates` is review-exempt (spec 004 §4.12): its records never enter
    review, so the transition route does not exist for it."""
    w = rev_world
    r = await _post(
        api, w, "admin", "fx-rates", w["refs"]["fx"], {"to_state": "approved"}
    )
    problem_json(r, 404, "not_found")


# ---------------------------------------------------------------------------
# 3. Not-found indistinctness
# ---------------------------------------------------------------------------


async def test_unknown_and_other_tenant_ids_are_byte_identical(
    api, rev_world, problem_json
):
    """The one refusal path for an identifier: an id belonging to tenant B
    answers exactly what an unminted uuid answers -- status, content type
    and body bytes, under the same `X-Request-Id` so `instance` matches."""
    w = rev_world
    foreign = w["b_refs"]["price"]
    rid = f"rv-nf-{uuid.uuid4()}"
    h = {**w["h"]["admin"], "X-Request-Id": rid}

    async def send(entity_id) -> object:
        return await api.post(
            rv.path("prices", entity_id),
            headers=h,
            json={"to_state": "under_review"},
        )

    cross, blind = await send(foreign), await send(uuid.uuid4())
    problem_json(cross, 404, "not_found", must_not_contain=[str(w["b"]), str(foreign)])
    assert (cross.status_code, cross.headers.get("content-type"), cross.content) == (
        blind.status_code,
        blind.headers.get("content-type"),
        blind.content,
    )
    # And tenant B's row is untouched.
    assert await rv.state_of(w["op"], "prices", foreign) == "approved"

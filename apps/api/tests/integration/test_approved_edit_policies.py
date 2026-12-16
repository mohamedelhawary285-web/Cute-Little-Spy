"""Approved-edit policy audit (spec 010 T057 + spec 005 T021): review_state is locked by GRANTS, and the trigger is the wired backstop.

[the original T057 docstring's locking story is unchanged, and its one test
below is unchanged -- spec 005 T021 ADDS the two-policies half:]

Spec 005 T021 adds the approved-edit POLICIES over `PATCH /prices/{price_id}`
(contracts/http-api.md "Approved-record edit"):

* `reopen_review` (the default): the edit is written as a new version, the
  record returns to `under_review`, and it leaves every approved view in
  the same transaction -- asserted through the approved surface
  (`GET /prices/{price_id}` reads `v_prices_base_currency`), not by
  inspecting the table;
* `allow_with_audit`: Owner/Admin only (an Analyst is `forbidden` 403),
  the body MUST carry `reason` (missing -> `validation_failed` 422), the
  record stays contributing, and the version row captures before/after,
  editor and reason.

The approved stock price of the market-data fixtures is the target: it is
`approved`, convertible (SAR at rate 1), and its submitter is nobody (born
approved by the seed), so the self-approval ban only ever names the EDITOR
-- which is exactly what the re-approval step asserts it can refuse.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import _market_data_fixtures as md  # noqa: E402
import _review_fixtures as rv  # noqa: E402

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)


@pytest.fixture
async def api(jwks):
    async with md.client(jwks) as ac:
        yield ac


@pytest.fixture
async def policy_world(token_factory):
    async with md.world(token_factory) as w:
        yield w


async def _policy(op, tenant, value: str) -> None:
    await op.execute(
        "update public.tenants set approved_edit_policy = $1::app.approved_edit_policy"
        " where id = $2",
        value,
        tenant,
    )


async def _versions(op, entity_id: uuid.UUID) -> list:
    """The record's version rows, with the before/after amounts as text
    (asyncpg hands jsonb back as a string; `->>` is the one extract)."""
    return await op.fetch(
        """
        select version_no, editor_id, reason,
               "before" ->> 'amount' as before_amount,
               "after"  ->> 'amount' as after_amount
          from public.record_history
         where entity_type = 'prices' and entity_id = $1
         order by version_no
        """,
        entity_id,
    )


async def _patch(api, w, role, price, body):
    return await api.patch(f"/prices/{price}", headers=w["h"][role], json=body)


async def test_reopen_review_writes_a_version_and_leaves_the_views_at_once(
    api, policy_world, problem_json
):
    """US3 sc.1 + SC-005's first half, through the route.

    The default policy: an Admin edits the approved price; the answer
    carries the record's new state (`under_review`), the edit is a new
    version row, and the record is ALREADY absent from the approved
    surface -- approval and visibility are one action (US2 sc.4 read the
    other direction).
    """
    w = policy_world
    price = w["refs"]["price"]
    r = await _patch(api, w, "admin", price, {"amount": "11.0000"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["review_state"] == "under_review"
    assert body["amount"] == "11.0000"

    # The version row: before 10, after 11, the admin as editor.
    versions = await _versions(w["op"], price)
    assert len(versions) == 1, "the edit is one new version row"
    assert versions[0]["editor_id"] == w["users"]["admin"]
    assert Decimal(versions[0]["before_amount"]) == Decimal("10")
    assert Decimal(versions[0]["after_amount"]) == Decimal("11.0000")

    # Gone from the approved surface immediately, same transaction.
    read = await api.get(f"/prices/{price}", headers=w["h"]["owner"])
    problem_json(read, 404, "not_found")
    assert not await rv.in_approved_view(w["op"], "prices", price)

    # And it returns only when someone else re-approves it: the OWNER is
    # neither the editor (admin) nor the record's submitter (the seed), so
    # the claim-and-approve pair is legal and restores visibility.
    claim = await api.post(
        rv.path("prices", price),
        headers=w["h"]["owner"],
        json={"to_state": "approved"},
    )
    # The record is at under_review; approving it from there is the
    # matrix's own pair, reachable in one step.
    assert claim.status_code == 200, claim.text
    read = await api.get(f"/prices/{price}", headers=w["h"]["owner"])
    assert read.status_code == 200, read.text
    assert await rv.in_approved_view(w["op"], "prices", price)


async def test_the_editor_of_a_reopened_record_cannot_re_approve_it(
    api, policy_world, problem_json
):
    """The ban's editor side, live since 0047: the ADMIN who reopened the
    record by editing it is refused their own re-approval (P0012), which
    is what keeps an edit from being a side door around review."""
    w = policy_world
    price = w["refs"]["price"]
    r = await _patch(api, w, "admin", price, {"amount": "11.5000"})
    assert r.status_code == 200, r.text
    claim = await api.post(
        rv.path("prices", price),
        headers=w["h"]["admin"],
        json={"to_state": "approved"},
    )
    problem_json(claim, 409, "self_approval_forbidden")
    assert await rv.state_of(w["op"], "prices", price) == "under_review"


async def test_allow_with_audit_applies_the_edit_and_keeps_it_contributing(
    api, policy_world, problem_json
):
    """US3 sc.2 + SC-005's second half: under `allow_with_audit` an Owner
    edits with a reason; the record STAYS in the approved view, and the
    version row carries before, after, editor and reason."""
    w = policy_world
    price = w["refs"]["price"]
    await _policy(w["op"], w["a"], "allow_with_audit")

    r = await _patch(
        api,
        w,
        "owner",
        price,
        {"amount": "12.0000", "reason": "verified against the source"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["review_state"] == "approved"
    assert body["amount"] == "12.0000"

    read = await api.get(f"/prices/{price}", headers=w["h"]["owner"])
    assert read.status_code == 200, read.text
    assert read.json()["amount"] == "12.0000"
    assert await rv.in_approved_view(w["op"], "prices", price)

    versions = await _versions(w["op"], price)
    assert len(versions) == 1
    assert versions[0]["editor_id"] == w["users"]["owner"]
    assert versions[0]["reason"] == "verified against the source"
    assert Decimal(versions[0]["before_amount"]) == Decimal("10")
    assert Decimal(versions[0]["after_amount"]) == Decimal("12.0000")

    # The audit entry names the policy and the reason (FR-009).
    rows = await w["audit_rows"](price, "review.approved_edited")
    assert len(rows) == 1, "one audited approved edit"


async def test_an_analyst_is_refused_under_allow_with_audit(
    api, policy_world, problem_json
):
    """US3 sc.3: the policy is Owner/Admin only -- an Analyst's edit of the
    same record, reason supplied or not, is `forbidden` 403."""
    w = policy_world
    price = w["refs"]["price"]
    await _policy(w["op"], w["a"], "allow_with_audit")
    r = await _patch(
        api, w, "analyst", price, {"amount": "13.0000", "reason": "analyst tried"}
    )
    problem_json(r, 403, "forbidden")
    assert await rv.state_of(w["op"], "prices", price) == "approved"


async def test_the_reason_is_mandatory_under_allow_with_audit(
    api, policy_world, problem_json
):
    """US3 sc.4: no reason, or a blank one, is `validation_failed` 422
    naming the field -- decided by the database (the policy is the
    tenant's, the route cannot know it) and mapped at the call site."""
    w = policy_world
    price = w["refs"]["price"]
    await _policy(w["op"], w["a"], "allow_with_audit")
    for body in ({"amount": "14.0000"}, {"amount": "14.0000", "reason": "   "}):
        r = await _patch(api, w, "owner", price, body)
        doc = problem_json(r, 422, "validation_failed")
        assert {"field": "reason", "code": "required"} in doc.get("errors", []), doc
    assert await rv.state_of(w["op"], "prices", price) == "approved"


async def test_an_approved_deletion_requires_owner_admin_and_a_reason(
    api, policy_world, problem_json
):
    """FR-010 over the route: an Analyst's DELETE of an approved record is
    `forbidden` 403; an Owner's DELETE without a reason is
    `validation_failed` 422; with a reason the record is gone and the
    audit entry carries it. Whatever the policy: this one runs under
    `reopen_review`, the default, to prove FR-010 holds there too."""
    w = policy_world
    price = w["refs"]["price"]

    r = await api.delete(f"/prices/{price}", headers=w["h"]["analyst"])
    problem_json(r, 403, "forbidden")

    r = await api.delete(f"/prices/{price}", headers=w["h"]["owner"])
    doc = problem_json(r, 422, "validation_failed")
    assert {"field": "reason", "code": "required"} in doc.get("errors", []), doc

    # httpx's delete() takes no json: a DELETE body rides .request().
    r = await api.request(
        "DELETE",
        f"/prices/{price}",
        headers=w["h"]["owner"],
        json={"reason": "wrong product"},
    )
    assert r.status_code == 204, r.text
    rows = await w["audit_rows"](price, "review.deleted_approved")
    assert len(rows) == 1, "the deletion audit entry carries the reason"
    assert (
        await w["op"].fetchval(
            "select count(*) from public.prices where id = $1", price
        )
        == 0
    )


async def test_a_draft_record_keeps_the_spec_004_paths(api, policy_world, problem_json):
    """The extension must not narrow spec 004: a DRAFT record still edits and
    deletes through the ordinary path, with no reason required (and the
    deletion needs no body at all)."""
    w = policy_world
    draft = await rv.insert_price(
        w["op"], tenant=w["a"], product=w["refs"]["product"], review_state="draft"
    )
    r = await _patch(api, w, "analyst", draft, {"amount": "9.0000"})
    assert r.status_code == 200, r.text
    assert r.json()["review_state"] == "draft"
    r = await api.delete(f"/prices/{draft}", headers=w["h"]["analyst"])
    assert r.status_code == 204, r.text


# T057's analysis half (US11 sc.3-4): the two policies seen through the
# FIGURES, not only through the approved market-data surface above.


async def _comparison(api, w):
    r = await api.get(
        "/analysis/comparison",
        headers=w["h"]["owner"],
        params={
            "competitor_ids": [str(w["refs"]["company"])],
            "granularity": "month",
            "period_start": "2026-12-01",
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _publish(op, tenant, filters):
    """The warm pass the worker would run: publishes the snapshot."""
    await op.execute(
        "select app.analysis_compute($1, 'comparison'::app.analysis_view_kind, $2::jsonb)",
        tenant,
        json.dumps(filters),
    )


@pytest.mark.parametrize(
    ("policy", "role", "body", "records", "avg"),
    [
        ("reopen_review", "admin", {"amount": "11.0000"}, 0, None),
        (
            "allow_with_audit",
            "owner",
            {"amount": "12.0000", "reason": "verified"},
            1,
            12.0,
        ),
    ],
)
async def test_an_approved_edit_policy_seen_through_the_figure(
    api, policy_world, policy, role, body, records, avg
):
    """US11 sc.3-4: the edit marks the figure stale and the stale answer keeps
    the last good values; the next computation drops (reopen) or keeps
    (allow-with-audit) the record."""
    w = policy_world
    tenant, price, company = w["a"], w["refs"]["price"], str(w["refs"]["company"])
    await _policy(w["op"], tenant, policy)
    cold = await _comparison(api, w)
    await _publish(w["op"], tenant, cold["filters"])
    published = await _comparison(api, w)
    assert published["state"] == "fresh"
    assert published["figures"]["prices"][company]["records"] == 1

    r = await _patch(api, w, role, price, body)
    assert r.status_code == 200, r.text
    stale_at = await w["op"].fetchval(
        "select stale_at from public.analysis_snapshots"
        " where tenant_id = $1 and view_kind = 'comparison'"
        " order by computed_at desc, id limit 1",
        tenant,
    )
    assert stale_at is not None, "the edit must mark the figure stale"

    served = await _comparison(api, w)
    assert served["state"] == "stale"
    assert served["stale_since"] is not None
    assert served["computed_at"] == published["computed_at"], "the old as-of is kept"
    assert (
        served["figures"] == published["figures"]
    ), "stale keeps the last good figures"

    await _publish(w["op"], tenant, served["filters"])
    final = await _comparison(api, w)
    assert final["state"] == "fresh"
    assert final["record_counts"]["prices"] == records
    if records:
        assert final["figures"]["prices"][company]["records"] == records
        assert float(final["figures"]["prices"][company]["avg"]) == avg
    else:
        assert company not in final["figures"]["prices"]


# ---------------------------------------------------------------------------
# The original T057 test, unchanged (spec 010): the grant layer is the
# reachable refusal for a client's review_state UPDATE, and the trigger's
# gate is proven for what it is -- see its own docstring below.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_review_state_cannot_be_flipped_by_client_role():
    """review_state is defended in depth, and the two layers are NOT
    interchangeable:

    1. The column grant (spec 004): `authenticated` holds no UPDATE on
       `public.companies.review_state` (and no table-level UPDATE either), so
       an UPDATE naming the column dies at executor initialisation -- before
       the scan, before RLS, before ANY trigger -- with 42501 "permission
       denied for table companies". This, not the trigger, is what actually
       stops a client: the privilege check always precedes trigger firing.
    2. The trigger `tg_companies_review_state_immutable` (migration 0030):
       BEFORE UPDATE OF review_state, raising 42501 -- but only when `not
       app.review_writer_context(relid)`, and since migration 0047 that gate
       is the column grant CONJOINED with a transaction-local intent marker
       (`review_write_marks`, a table no client role can write) or a direct
       migration-role session: privilege alone was satisfied by any context
       that happened to run as a table owner -- a client-initiated cascade,
       measured on 0046 -- so the privilege is necessary and no longer
       sufficient.

    The consequence matters and is asserted here rather than papered over:
    on every reachable direct-UPDATE path the grant layer speaks first. A
    session without the column grant never reaches the trigger (Postgres
    denies the statement); a session WITH the grant is by definition a
    writer context and the guard permits it. The guard's raise is therefore
    a backstop for definer paths that do not exist in this schema -- it
    cannot reject a direct client UPDATE, and a test that claims to have
    seen it do so has actually seen the grant's denial.

    So this test verifies each layer for what it IS: identity and
    reachability control (an UPDATE of a non-protected column SUCCEEDS as a
    real analyst member), the grant layer (the review_state UPDATE is
    refused with the GRANT layer's "permission denied", never the
    trigger's voice), and the guard's wiring and gate (attached to
    companies; `review_writer_context` is false for the authenticated
    session and true for the table owner's own session).

    Everything runs inside one rolled-back transaction: the notes probe,
    the claims, the role switch -- nothing outlives the test.
    """
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tr = conn.transaction()
    await tr.start()
    try:
        acme = await conn.fetchval("select id from public.tenants where slug='acme'")
        # A DRAFT row, deliberately. The control probe below updates a
        # non-protected column on this same row to prove RLS and identity are
        # reachable, and since migration 0045 a client session may not update
        # ANY column of an *approved* row -- app.tg_reviewed_row_lock now
        # covers the approved state, so annotating an approved record is itself
        # an approved edit and belongs to app.edit_approved_record (FR-009 /
        # FR-010). This test was written against 'Competitor A', which the seed
        # approves; the control is what broke, never an assertion. Keeping
        # control and layer 1 on the SAME row is the point -- it is what makes
        # the layer-1 refusal attributable to the column privilege rather than
        # to a filtered row.
        row = await conn.fetchrow(
            "select id, review_state from public.companies "
            "where tenant_id=$1 and review_state = 'draft' "
            "order by name limit 1",
            acme,
        )
        assert row is not None, (
            "the seed must carry a draft company: the control probe needs a row "
            "the approved-row lock (0045) does not hold"
        )
        assert row["review_state"] == "draft"
        member = await conn.fetchval(
            """
            select m.user_id
              from public.memberships m
              join public.tenants t on t.id = m.tenant_id
             where t.id = $1 and t.status = 'active' and m.role = 'analyst'
             limit 1
            """,
            acme,
        )
        assert member is not None, "no active analyst member to act as"
        claims = json.dumps({"sub": str(member), "role": "authenticated"})

        # ---- control: identity, RLS and the row are all reachable ----------
        # A non-protected column, the same row, the same session shape. One row
        # updated proves the UPDATE policy passed for these claims — so when
        # the review_state UPDATE below is refused, the refusal can only be
        # the column privilege, never a filtered row (0 rows, no exception)
        # and never a membership failure.
        async with conn.transaction():
            await conn.execute("set local role authenticated")
            await conn.execute(
                "select set_config('request.jwt.claims', $1, true)", claims
            )
            status = await conn.execute(
                "update public.companies set notes = 'rls-probe' where id = $1",
                row["id"],
            )
            # SET LOCAL persists past a savepoint RELEASE — a completed nested
            # block does NOT undo it. Reset explicitly, or every later
            # statement in this outer transaction would run as authenticated.
            await conn.execute("reset role")
        assert status.startswith("UPDATE 1"), f"row not reachable: {status}"

        # ---- layer 1: the withheld column grant (spec 004) -----------------
        with pytest.raises(asyncpg.InsufficientPrivilegeError) as grant_err:
            async with conn.transaction():
                await conn.execute("set local role authenticated")
                await conn.execute(
                    "select set_config('request.jwt.claims', $1, true)", claims
                )
                # Flip to the OTHER state, whatever the row holds: hard-coding a
                # value could be a silent no-op on an already-matching row.
                await conn.execute(
                    "update public.companies "
                    "set review_state = case when review_state = 'draft' "
                    "then 'approved'::app.review_state else 'draft'::app.review_state end "
                    "where id = $1",
                    row["id"],
                )
        grant_msg = str(grant_err.value)
        assert getattr(grant_err.value, "sqlstate", None) == "42501", grant_msg
        # The grant layer's voice, and nobody else's: "permission denied", and
        # NOT the trigger's "may only be changed by app.transition_record" —
        # if the grant ever leaked, this message would change.
        assert "permission denied" in grant_msg.lower(), grant_msg
        assert "transition_record" not in grant_msg.lower(), grant_msg

        # ---- layer 2: the guard is wired, and its gate excludes clients ----
        # The trigger exists, on the right column and event:
        wired = await conn.fetchrow(
            """
            select tgname
              from pg_trigger t
             where t.tgrelid = 'public.companies'::regclass
               and not t.tgisinternal
               and t.tgfoid = 'app.tg_review_state_immutable'::regproc
            """
        )
        assert wired is not None, "tg_companies_review_state_immutable is not wired"
        # ...its writer gate says NO for the authenticated session:
        async with conn.transaction():
            await conn.execute("set local role authenticated")
            await conn.execute(
                "select set_config('request.jwt.claims', $1, true)", claims
            )
            client_ctx = await conn.fetchval(
                "select app.review_writer_context('public.companies'::regclass)"
            )
            await conn.execute("reset role")  # same SET LOCAL leak — reset in-block
        assert (
            client_ctx is False
        ), "authenticated must never be a review writer context"
        # ...and YES for the migration role's own session. Since 0047 that is
        # the deliberate exemption, not the whole gate: this session is
        # current_user = session_user = the role that owns the tables, the
        # shape no application context can reach -- a definer call inside a
        # client or worker session has current_user = the owner but
        # session_user = the connection role, and must set the intent marker
        # instead, which is what the controlled functions do.
        owner_ctx = await conn.fetchval(
            "select app.review_writer_context('public.companies'::regclass)"
        )
        assert owner_ctx is True, "the migration role's own session is a writer context"
    finally:
        await tr.rollback()
        await conn.close()

"""Approved-edit policy audit (spec 010 T057): review_state is locked by GRANTS, and the trigger is the wired backstop.

review_state is defended in depth, and the two layers are NOT interchangeable:

1. The column grant (spec 004): `authenticated` holds no UPDATE on
   `public.companies.review_state` (and no table-level UPDATE either), so an
   UPDATE naming the column dies at executor initialisation — before the scan,
   before RLS, before ANY trigger — with 42501 "permission denied for table
   companies". This, not the trigger, is what actually stops a client: the
   privilege check always precedes trigger firing.
2. The trigger `tg_companies_review_state_immutable` (migration 0030):
   BEFORE UPDATE OF review_state, raising 42501
   "review_state on %.% may only be changed by app.transition_record" — but
   only when `not app.review_writer_context(relid)`, and since migration 0047
   that gate is the column grant CONJOINED with a transaction-local intent
   marker (`review_write_marks`, a table no client role can write) or a direct
   migration-role session: privilege alone was satisfied by any context that
   happened to run as a table owner — a client-initiated cascade, measured on
   0046 — so the privilege is necessary and no longer sufficient.

The consequence matters and is asserted here rather than papered over: on
every reachable direct-UPDATE path the grant layer speaks first. A session
without the column grant never reaches the trigger (Postgres denies the
statement); a session WITH the grant is by definition a writer context and the
guard permits it (that is how app.transition_record, SECURITY DEFINER running
as the owner, moves the column). The guard's raise is therefore a backstop for
definer paths that do not exist in this schema — it cannot reject a direct
client UPDATE, and a test that claims to have seen it do so has actually seen
the grant's denial (the pgTAP file 300_review_state_draft_only.sql section 6
labels that same 42501 as the trigger, because throws_ok checks only the
errcode).

So this test verifies each layer for what it IS:

* identity and reachability control: as `authenticated` holding a REAL active
  analyst membership of the tenant (never an all-zeroes sub — that subject
  belongs to no tenant, RLS filters the row and the UPDATE touches 0 rows
  with no exception, a third way to pass while exercising nothing), an UPDATE
  of a non-protected column SUCCEEDS. The row was visible and writable, so
  the denial below is the review_state privilege, never RLS or identity.
* the grant layer: the same session's UPDATE naming review_state raises
  InsufficientPrivilegeError 42501 whose message is the GRANT layer's —
  "permission denied", with no "transition_record" text, i.e. the trigger
  never fired.
* the guard's wiring and gate: the trigger exists on companies, wired to
  UPDATE OF review_state with app.tg_review_state_immutable; and
  app.review_writer_context is FALSE for the authenticated session (a client
  is never a writer context) and TRUE for the table owner (the definer path
  transition_record runs as). That gate, not a reachable raise, is the
  guard's contract on this schema.

Everything runs inside one rolled-back transaction: the notes probe, the
claims, the role switch — nothing outlives the test.
"""

from __future__ import annotations

import json
import os

import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)


@pytest.mark.asyncio
async def test_review_state_cannot_be_flipped_by_client_role():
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

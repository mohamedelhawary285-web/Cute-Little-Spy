"""`POST /reviews/bulk-approve` (spec 005 T026; FR-015, US5).

Ten AI records above a floor, approved through the SINGLE-record transition
per record (research R6: never a separate bulk writer), each carrying its
own review entries; a manual record above the same floor is untouched
(bulk approval exists for AI records only -- field observations do not
exist as a row type until spec 008, and the manual row is today's
stand-in for "not an AI extraction").

**The method-guard window.** `tg_*_method_manual_only` (0015) is BEFORE
INSERT OR UPDATE and refuses any non-manual row -- the transition the
bulk route drives is an UPDATE, so until spec 006 drops the guard, an AI
row cannot move at all with it enabled. pgTAP 460 seeds its AI rows and
runs its approvals with the trigger disabled inside its rolled-back
transaction; the API route runs on its own connection, so the window here
is explicit: disabled before the route is driven, re-enabled in a
`finally`, test-local and never left behind.

The partial-failure decision this file pins: **fail-all**. One refusing
record (a self-approval, say) fails the whole request with that record's
own problem and leaves NOTHING approved -- the request is one
transaction, so the count the route returns is always the truth, and a
refusal is never buried inside a smaller number. The alternative
(skip-and-count) would answer `{"approved": 9}` for a request whose
tenth record was refused for a reason the caller never sees.
"""

from __future__ import annotations

import contextlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import _market_data_fixtures as md  # noqa: E402
import _review_fixtures as rv  # noqa: E402

#: The floor the scenario bulk-approves above.
FLOOR = "0.80"


@contextlib.asynccontextmanager
async def ai_rows_movable(op):
    """The 460 window, held across the API call (see the module docstring)."""
    await op.execute(
        "alter table public.prices disable trigger tg_prices_method_manual_only"
    )
    try:
        yield
    finally:
        await op.execute(
            "alter table public.prices enable trigger tg_prices_method_manual_only"
        )


async def _ai_backlog(op, tenant, product, count: int) -> None:
    """`count` AI prices above the floor, born `submitted`, in ONE
    disable/enable bracket -- the seeding shape a backlog test needs (the
    per-row helper would pay the two `ALTER`s once per row)."""
    tx = op.transaction()
    await tx.start()
    try:
        await op.execute(
            "alter table public.prices disable trigger tg_prices_method_manual_only"
        )
        await op.executemany(
            """
            insert into public.prices (tenant_id, product_id, amount, currency,
                                       effective_from, method, confidence,
                                       review_state)
            values ($1, $2, 10, 'SAR', '2026-12-01', 'ai', 0.90, 'submitted')
            """,
            [(tenant, product)] * count,
        )
        await op.execute(
            "alter table public.prices enable trigger tg_prices_method_manual_only"
        )
    except Exception:
        await tx.rollback()
        raise
    await tx.commit()


@pytest.fixture
async def api(jwks):
    async with md.client(jwks) as ac:
        yield ac


@pytest.fixture
async def bulk_world(token_factory):
    async with md.world(token_factory) as w:
        yield w


async def _seed(w, *, submitted: int = 6, claimed: int = 4) -> dict[str, list]:
    """`submitted` AI prices above the floor born at `submitted`, `claimed`
    AI prices above the floor born at `under_review` (already claimed -- a
    reviewer part-way through), one manual price above the floor, and one
    AI price BELOW the floor. Only the first two groups are candidates."""
    op = w["op"]
    out: dict[str, list] = {"submitted": [], "claimed": [], "manual": [], "below": []}
    for _ in range(submitted):
        out["submitted"].append(
            await rv.insert_ai_price(
                op, tenant=w["a"], product=w["refs"]["product"], confidence="0.90"
            )
        )
    for _ in range(claimed):
        out["claimed"].append(
            await rv.insert_ai_price(
                op,
                tenant=w["a"],
                product=w["refs"]["product"],
                confidence="0.85",
                review_state="under_review",
            )
        )
    out["manual"].append(
        await rv.insert_price(
            op,
            tenant=w["a"],
            product=w["refs"]["product"],
            review_state="submitted",
        )
    )
    out["below"].append(
        await rv.insert_ai_price(
            op, tenant=w["a"], product=w["refs"]["product"], confidence="0.50"
        )
    )
    return out


async def _bulk(api, w, role="analyst", body=None):
    return await api.post(
        "/reviews/bulk-approve",
        headers=w["h"][role],
        json=body or {"dimension": "prices", "confidence_min": FLOOR},
    )


async def test_ten_ai_records_above_the_floor_are_approved_with_entries(
    api, bulk_world
):
    """US5 sc.1: all ten approved, each through the single-record
    transition -- a born-submitted record gets its CLAIM and its APPROVAL
    (the full lifecycle, FR-015), an already-claimed one just its approval.
    Every record carries its own review entries and audit rows."""
    w = bulk_world
    seeded = await _seed(w)
    async with ai_rows_movable(w["op"]):
        r = await _bulk(api, w)
    assert r.status_code == 200, r.text
    assert r.json() == {"approved": 10}

    op = w["op"]
    for row in (*seeded["submitted"], *seeded["claimed"]):
        assert await rv.state_of(op, "prices", row) == "approved"
        entries = await rv.review_entries(op, "prices", row)
        targets = [e["to_state"] for e in entries]
        # The submitted ones were claimed first: the full lifecycle.
        if row in seeded["submitted"]:
            assert targets == ["under_review", "approved"], targets
        else:
            assert targets == ["approved"], targets
        approved = await w["audit_rows"](row, "review.approved")
        assert len(approved) == 1, "one approval audit row per record"
        if row in seeded["submitted"]:
            claimed = await w["audit_rows"](row, "review.claimed")
            assert len(claimed) == 1


async def test_the_manual_record_and_the_below_floor_record_are_untouched(
    api, bulk_world
):
    """US5 sc.2's today-shape: bulk approval applies to AI records only
    (the manual row stands in for a field submission, which has no row
    type until spec 008), and only above the floor the caller named."""
    w = bulk_world
    seeded = await _seed(w)
    async with ai_rows_movable(w["op"]):
        r = await _bulk(api, w)
    assert r.json() == {"approved": 10}

    op = w["op"]
    for row in (*seeded["manual"], *seeded["below"]):
        assert await rv.state_of(op, "prices", row) == "submitted"
        assert await w["audit_rows"](row, "review.approved") == []


@pytest.mark.parametrize("role", ("viewer", "field_supervisor"))
async def test_only_reviewers_bulk_approve(api, bulk_world, problem_json, role):
    w = bulk_world
    await _seed(w)
    r = await _bulk(api, w, role=role)
    problem_json(r, 403, "forbidden")


async def test_an_unknown_dimension_is_not_found(api, bulk_world, problem_json):
    w = bulk_world
    r = await _bulk(api, w, body={"dimension": "warp-drives", "confidence_min": FLOOR})
    problem_json(r, 404, "not_found")


async def test_fx_rates_is_not_bulk_approvable(api, bulk_world, problem_json):
    """Review-exempt (spec 004 §4.12): the same refusal as an unknown one."""
    w = bulk_world
    r = await _bulk(api, w, body={"dimension": "fx-rates", "confidence_min": FLOOR})
    problem_json(r, 404, "not_found")


@pytest.mark.parametrize("floor", ["1.5", "-0.1"])
async def test_a_floor_outside_zero_to_one_is_422(api, bulk_world, problem_json, floor):
    w = bulk_world
    r = await _bulk(api, w, body={"dimension": "prices", "confidence_min": floor})
    problem_json(r, 422, "validation_failed")


async def test_one_request_is_bounded_and_repeated_calls_drain_the_backlog(
    api, bulk_world
):
    """The CodeRabbit #10 bound, proven: one request approves at most
    `BULK_MAX_PER_REQUEST` (the list cap), so its transaction stays inside
    the request budget whatever the backlog -- a count AT the ceiling tells
    the caller to call again, and the second call drains the rest."""
    from api.routers.reviews import BULK_MAX_PER_REQUEST

    w = bulk_world
    op = w["op"]
    backlog = BULK_MAX_PER_REQUEST + 5
    await _ai_backlog(op, w["a"], w["refs"]["product"], backlog)

    async with ai_rows_movable(op):
        first = await _bulk(api, w)
        assert first.status_code == 200, first.text
        assert first.json() == {"approved": BULK_MAX_PER_REQUEST}

        still_pending = await op.fetchval(
            "select count(*) from public.prices"
            " where tenant_id = $1 and method = 'ai'"
            "   and review_state::text = 'submitted'",
            w["a"],
        )
        assert still_pending == 5

        second = await _bulk(api, w)
        assert second.json() == {"approved": 5}

    approved = await op.fetchval(
        "select count(*) from public.prices"
        " where tenant_id = $1 and method = 'ai'"
        "   and review_state::text = 'approved'",
        w["a"],
    )
    assert approved == backlog


async def test_one_refusal_fails_the_whole_request_and_approves_nothing(
    api, bulk_world, problem_json
):
    """The pinned partial-failure rule: the ANALYST submits one candidate
    themselves, then runs the bulk action -- their own record is refused
    with `self_approval_forbidden` 409, and the ENTIRE request rolls back:
    the other candidate is left exactly where it was, so the count this
    route ever returns is the whole truth."""
    w = bulk_world
    op = w["op"]
    # The analyst's OWN submission: an AI record above the floor, submitted
    # by them -- a candidate the bulk action must refuse for.
    theirs = await rv.insert_ai_price(
        op,
        tenant=w["a"],
        product=w["refs"]["product"],
        confidence="0.90",
        review_state="draft",
    )
    other = await rv.insert_ai_price(
        op, tenant=w["a"], product=w["refs"]["product"], confidence="0.90"
    )
    as_analyst = await rv.user_conn(w["users"]["analyst"])
    try:
        # The seeding transition is itself an UPDATE of an AI row: the
        # window covers it too (see the module docstring).
        async with ai_rows_movable(w["op"]):
            await rv.transition(as_analyst, "prices", theirs, "submitted")
            r = await _bulk(api, w)
    finally:
        await rv.close(as_analyst)
    problem_json(r, 409, "self_approval_forbidden")

    # Nothing was approved -- the analyst's record AND the stranger's.
    assert await rv.state_of(op, "prices", theirs) == "submitted"
    assert await rv.state_of(op, "prices", other) == "submitted"
    assert await w["audit_rows"](other, "review.approved") == []
    assert await rv.review_entries(op, "prices", other) == []

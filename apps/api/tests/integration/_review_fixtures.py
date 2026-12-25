"""Shared seeding for the spec-005 review-lifecycle tests.

Imported by the review test files beside it. Nothing here asserts anything:
it is the one place that knows how to put a record into a pending state with
a REAL submitter identity, which no client path can do (FR-008: rows are
moved only through the transition function).

Rows are inserted directly on the admin connection (the migration role's
own session satisfies the reviewed-row guard's owner exemption, exactly as
`_market_data_fixtures.STOCK_SQL` relies on), and then MOVED with
`app.transition_record` on a dedicated connection acting as one user --
claims installed, `set role authenticated` -- which is how the pgTAP files
(420, 430, 491) seed their states. A submitter seeded this way is a real
actor id in `record_reviews`, which is what makes the no-self-approval ban
(checked against the submitter by `transition_record`) observable through
the API.

AI rows need `tg_<table>_method_manual_only` disabled for the insert
(0015 refuses any non-manual method outright while `uploads` does not
exist -- the pgTAP 460 note): the disable and the re-enable bracket the
inserts inside ONE transaction, so the committed database never carries a
disabled trigger.
"""

from __future__ import annotations

import json
import os
import uuid
from typing import Any

import asyncpg

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)

#: The reviewable dimensions as the API speaks them (http-api.md: the
#: dimension slugs of the market-data surface), with the entity_type each
#: one carries in `app.reviewable_dimension` / `v_review_queue`. `fx-rates`
#: is review-exempt (spec 004 §4.12) and deliberately absent.
REVIEWABLE: dict[str, str] = {
    "companies": "companies",
    "products": "products",
    "features": "features",
    "prices": "prices",
    "market-share": "market_share",
    "reviews": "reviews",
    "messaging": "messaging",
    "headcount": "headcount",
    "locations": "locations",
    "store-images": "store_images",
    "campaigns": "campaigns",
    "promotions": "promotions",
}

#: The seven lifecycle states (data-model §7), for parametrising sweeps.
STATES = (
    "draft",
    "submitted",
    "under_review",
    "correction_requested",
    "resubmitted",
    "approved",
    "rejected",
)

#: The pending population exactly as `v_review_queue` defines it (0033):
#: the queue's states, not every state.
PENDING = ("submitted", "under_review", "correction_requested", "resubmitted")

#: Every state the bulk-approve path can carry to `approved`: the matrix
#: allows the decision from `under_review` and `resubmitted` only, so a
#: `submitted` candidate is CLAIMED first (the full lifecycle, FR-015).
#: `correction_requested` is not a candidate: the matrix sends it back
#: through resubmission, never straight to a decision.
BULKABLE = ("submitted", "under_review", "resubmitted")


async def connect() -> asyncpg.Connection:
    """The admin (migration role) connection, autocommit, no statement cache."""
    return await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)


async def user_conn(user_id: uuid.UUID, email: str | None = None) -> asyncpg.Connection:
    """A connection acting as `user_id`: claims installed for the session,
    `set role authenticated` so every definer guard sees a real client.

    Seeding through THIS shape (rather than the admin connection) is what
    records the actor as the submitter of the transition it performs.
    """
    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    claims = {"sub": str(user_id), "role": "authenticated", "aal": "aal1"}
    if email:
        claims["email"] = email
    await conn.execute(
        "select set_config('request.jwt.claims', $1, false)", json.dumps(claims)
    )
    await conn.execute("set role authenticated")
    return conn


async def close(conn: asyncpg.Connection) -> None:
    """Release a user connection: back to the admin role, then close.

    `reset role` first because the connection was authenticated as the
    migration role: closing it as `authenticated` works, but leaving the
    role set would keep the session's privileges narrow for any reuse.
    """
    await conn.execute("reset role")
    await conn.close()


async def transition(
    conn: asyncpg.Connection,
    table: str,
    entity_id: uuid.UUID,
    to_state: str,
    reason: str | None = None,
) -> None:
    """`app.transition_record` on `conn`, which decides the actor from claims."""
    await conn.execute(
        "select app.transition_record($1, $2, $3::app.review_state, $4)",
        table,
        entity_id,
        to_state,
        reason,
    )


async def insert_price(
    op: asyncpg.Connection,
    *,
    tenant: uuid.UUID,
    product: uuid.UUID,
    method: str = "manual",
    confidence: str | None = None,
    review_state: str = "draft",
    amount: str = "10.0000",
) -> uuid.UUID:
    """One `prices` row in a chosen state, inserted as the migration role.

    `review_state` on an INSERT is legal for any session (the immutability
    guard is BEFORE UPDATE); a row born `submitted` carries NO submitter
    entry, which is exactly what the seeding of states that must not have
    one wants -- for a real submitter, insert at `draft` and call
    `transition(..., 'submitted')` on a `user_conn`.
    """
    return await op.fetchval(
        """
        insert into public.prices (tenant_id, product_id, amount, currency,
                                   effective_from, method, confidence, review_state)
        values ($1, $2, $3::numeric, 'SAR', '2026-12-01', $4::text,
                $5::numeric, $6::app.review_state)
        returning id
        """,
        tenant,
        product,
        amount,
        method,
        confidence,
        review_state,
    )


async def insert_ai_price(
    op: asyncpg.Connection,
    *,
    tenant: uuid.UUID,
    product: uuid.UUID,
    confidence: str,
    review_state: str = "submitted",
) -> uuid.UUID:
    """An AI-method price, built the way pgTAP 460 builds one.

    `tg_prices_method_manual_only` (0015) refuses any non-manual insert
    outright, with no exemption for the owner session, so it is disabled
    for the insert and re-enabled before the commit -- one transaction, so
    the live database never observes a disabled trigger.
    """
    tx = op.transaction()
    await tx.start()
    try:
        await op.execute(
            "alter table public.prices disable trigger tg_prices_method_manual_only"
        )
        row = await insert_price(
            op,
            tenant=tenant,
            product=product,
            method="ai",
            confidence=confidence,
            review_state=review_state,
        )
        await op.execute(
            "alter table public.prices enable trigger tg_prices_method_manual_only"
        )
    except Exception:
        await tx.rollback()
        raise
    await tx.commit()
    return row


async def review_entries(
    op: asyncpg.Connection, table: str, entity_id: uuid.UUID
) -> list[Any]:
    """The record's review trail, oldest first."""
    return await op.fetch(
        """
        select actor_id, actor_type, from_state::text, to_state::text, reason
          from public.record_reviews
         where entity_type = $1::app.reviewable_dimension and entity_id = $2
         order by created_at
        """,
        table,
        entity_id,
    )


async def state_of(op: asyncpg.Connection, table: str, entity_id: uuid.UUID) -> str:
    """The row's current review_state, read as the migration role."""
    return await op.fetchval(
        f"select review_state::text from public.{table} where id = $1", entity_id
    )


async def in_approved_view(
    op: asyncpg.Connection, table: str, entity_id: uuid.UUID
) -> bool:
    """Whether the record is visible in its `v_approved_<table>` view."""
    return await op.fetchval(
        f"select exists (select 1 from public.v_approved_{table} where id = $1)",
        entity_id,
    )


def path(slug: str, entity_id: Any) -> str:
    """The transition route's path for one record."""
    return f"/reviews/{slug}/{entity_id}/transition"

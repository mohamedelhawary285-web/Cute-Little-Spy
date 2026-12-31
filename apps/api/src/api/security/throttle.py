"""The sign-in throttle (spec 001 T055; FR-021, FR-021a-d; research RD-01).

Three independent caps, all per clock hour, all on SHA-256 digests so neither an
address nor an IP is ever held in the clear (`public.auth_throttle*`, 0014):

    per address   10 failed attempts                              FR-021
    per origin    100 failed attempts                              FR-021b
    per origin    20 distinct addresses ATTEMPTED (any outcome)    FR-021b, FR-021d

plus a 1-2-4-8 second delay on attempts after an address's fifth failure.

The flow, per attempt:

1. `consult` RESERVES the attempt (`app.throttle_reserve`, 0054): one atomic
   upsert per counter, so concurrent attempts serialise on the counter row and
   a burst can never be admitted past the cap -- a read-then-attempt check
   would let every request of a burst read "nine" and all reach the password
   check. Its short transaction commits before anything else happens.
2. The escalating delay is awaited by the caller AFTER that transaction has
   closed and the connection is back in the pool: a sleeping attempt holds no
   database connection (FR-021).
3. A failed password keeps its reservation -- that IS the counted failure.
   Anything else (a success, a provider error, a magic link or a reset) calls
   `refund`, again in its own transaction, never the request's. A refund that
   fails is logged and passed over: the answer is settled by then, and a right
   password must not be refused for it. The attempt then counts for its hour.

Windows expire on their own (and are pruned hourly), so a refusal clears with no
administrator, support request or password reset (FR-021a). Every refusal is the
same `rate_limited` body whether or not the address has an account (FR-021c).
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from dataclasses import dataclass

__all__ = [
    "DISTINCT_ADDRESS_LIMIT",
    "EMAIL_FAILURE_LIMIT",
    "ORIGIN_FAILURE_LIMIT",
    "Decision",
    "consult",
    "consult_origin",
    "delay_for",
    "email_key",
    "origin_key",
    "pause",
    "refund",
    "refund_origin",
]

log = logging.getLogger("api.throttle")

EMAIL_FAILURE_LIMIT = 10
ORIGIN_FAILURE_LIMIT = 100
DISTINCT_ADDRESS_LIMIT = 20
#: Failures before the escalating delay starts.
DELAY_AFTER = 5
DELAY_CAP_SECONDS = 8

#: The awaited sleep. A module attribute so a test can record the delays
#: instead of waiting 23 seconds for them.
sleep = asyncio.sleep


@dataclass(frozen=True, slots=True)
class Decision:
    allowed: bool
    retry_after: int
    #: Seconds to await before the attempt is made, after this check's
    #: transaction has closed.
    delay: int


def email_key(email: str) -> bytes:
    """SHA-256 of the trimmed, lowercased address -- the only form stored."""
    return hashlib.sha256(email.strip().lower().encode("utf-8")).digest()


def origin_key(origin: str) -> bytes:
    """SHA-256 of the origin, domain-separated from the address digests."""
    return hashlib.sha256(b"origin:" + origin.encode("utf-8")).digest()


def delay_for(failures: int) -> int:
    """1, 2, 4, 8, 8... seconds for the attempts after the fifth failure."""
    if failures < DELAY_AFTER:
        return 0
    return min(DELAY_CAP_SECONDS, 2 ** (failures - DELAY_AFTER))


async def own_transaction(sql: str, *args):
    """Run one statement as `authenticated` in a short transaction of its own."""
    from api.db import get_pool

    async with (await get_pool()).acquire() as conn, conn.transaction():
        await conn.execute("set local role authenticated")
        return await conn.fetchrow(sql, *args)


async def consult(email: str, origin: str) -> Decision:
    """Reserve this attempt against every cap, or refuse it."""
    row = await own_transaction(
        "select allowed, retry_after_seconds, prior_failures"
        " from app.throttle_reserve($1, $2, $3, $4, $5)",
        email_key(email),
        origin_key(origin),
        EMAIL_FAILURE_LIMIT,
        ORIGIN_FAILURE_LIMIT,
        DISTINCT_ADDRESS_LIMIT,
    )
    if not row["allowed"]:
        return Decision(False, row["retry_after_seconds"], 0)
    return Decision(True, 0, delay_for(row["prior_failures"]))


async def _give_back(sql: str, *args) -> None:
    try:
        await own_transaction(sql, *args)
    except Exception:
        log.exception("a sign-in attempt could not be given back")


async def refund(email: str, origin: str) -> None:
    """Give back a reserved attempt that was not a failed password. Never fails."""
    await _give_back(
        "select app.throttle_refund($1, $2)", email_key(email), origin_key(origin)
    )


async def consult_origin(origin: str) -> Decision:
    """Reserve one attempt against the visitor's origin cap only (R3, R9).

    `POST /auth/confirm` has no address to key the email and distinct-address
    counters on, so it shares the `origin` scope with sign-in: the reservation
    is one atomic upsert (`app.throttle_check_and_count`), so a burst still
    serialises on the counter row. A refusal gives its own increment back at
    once (`app.origin_attempt_refund`, 0068), so attempts refused at the cap
    do not count past it; an admitted attempt keeps its slot until
    `refund_origin` or it ends as a counted failure.
    """
    row = await own_transaction(
        "select allowed, retry_after_seconds"
        " from app.throttle_check_and_count($1, $2, $3)",
        "origin",
        origin_key(origin),
        ORIGIN_FAILURE_LIMIT,
    )
    if not row["allowed"]:
        await refund_origin(origin)
        return Decision(False, row["retry_after_seconds"], 0)
    return Decision(True, 0, 0)


async def refund_origin(origin: str) -> None:
    """Give back one reserved visitor attempt (`app.origin_attempt_refund`).

    The 0068 function accepts the two visitor scopes only, never `email`, so
    this cannot reset a password-guess cap; the count never drops below zero.
    Like `refund`, it never fails.
    """
    await _give_back(
        "select app.origin_attempt_refund($1, $2)", "origin", origin_key(origin)
    )


async def pause(decision: Decision) -> None:
    """Await the escalating delay. Call only with no connection held."""
    if decision.delay:
        await sleep(decision.delay)

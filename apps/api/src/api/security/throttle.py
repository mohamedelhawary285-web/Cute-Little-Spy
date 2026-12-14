"""The sign-in throttle (spec 001 T055; FR-021, FR-021a-d; research RD-01).

Three independent caps, all per clock hour, all on SHA-256 digests so neither an
address nor an IP is ever held in the clear (`public.auth_throttle*`, 0014):

    per address   10 failed attempts                              FR-021
    per origin    100 failed attempts                              FR-021b
    per origin    20 distinct addresses ATTEMPTED (any outcome)    FR-021b, FR-021d

plus a 1-2-4-8 second delay on attempts after an address's fifth failure.

The flow, per attempt:

1. `consult` -- in its OWN short transaction: peek both failure counters
   (`app.throttle_peek`, 0054: reads, never counts) and record the
   (origin, address) pair (`app.throttle_count_distinct_pair`: a pair is an
   attempt, so it IS counted, success or not). Commit. Refused -> 429.
2. The escalating delay is awaited by the caller AFTER that transaction has
   closed and the connection is back in the pool: a sleeping attempt holds no
   database connection (FR-021).
3. On a failed attempt, `record_failure` counts it, again in its own
   transaction -- never in the request's, which a 4xx response rolls back.

Windows expire on their own (and are pruned hourly), so a refusal clears with no
administrator, support request or password reset (FR-021a). Every refusal is the
same `rate_limited` body whether or not the address has an account (FR-021c):
failures are counted for addresses with no account exactly as for real ones.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass

__all__ = [
    "DISTINCT_ADDRESS_LIMIT",
    "EMAIL_FAILURE_LIMIT",
    "ORIGIN_FAILURE_LIMIT",
    "Decision",
    "consult",
    "delay_for",
    "email_key",
    "origin_key",
    "pause",
    "record_failure",
]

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


async def _short_transaction():
    from api.db import get_pool

    return (await get_pool()).acquire()


async def consult(email: str, origin: str) -> Decision:
    """Consult every cap before an attempt; record the attempted pair."""
    e_key, o_key = email_key(email), origin_key(origin)
    async with await _short_transaction() as conn:
        async with conn.transaction():
            await conn.execute("set local role authenticated")
            e_fail, e_retry = await conn.fetchrow(
                "select failures, retry_after_seconds from app.throttle_peek('email', $1)",
                e_key,
            )
            o_fail, o_retry = await conn.fetchrow(
                "select failures, retry_after_seconds from app.throttle_peek('origin', $1)",
                o_key,
            )
            pair_ok = await conn.fetchval(
                "select allowed from app.throttle_count_distinct_pair($1, $2, $3)",
                o_key,
                e_key,
                DISTINCT_ADDRESS_LIMIT,
            )
    if e_fail >= EMAIL_FAILURE_LIMIT:
        return Decision(False, e_retry, 0)
    if o_fail >= ORIGIN_FAILURE_LIMIT or not pair_ok:
        return Decision(False, o_retry, 0)
    return Decision(True, 0, delay_for(e_fail))


async def record_failure(email: str, origin: str) -> None:
    """Count one failed attempt against the address and the origin."""
    async with await _short_transaction() as conn:
        async with conn.transaction():
            await conn.execute("set local role authenticated")
            await conn.execute(
                "select app.throttle_check_and_count('email', $1, $2)",
                email_key(email),
                EMAIL_FAILURE_LIMIT,
            )
            await conn.execute(
                "select app.throttle_check_and_count('origin', $1, $2)",
                origin_key(origin),
                ORIGIN_FAILURE_LIMIT,
            )


async def pause(decision: Decision) -> None:
    """Await the escalating delay. Call only with no connection held."""
    if decision.delay:
        await sleep(decision.delay)

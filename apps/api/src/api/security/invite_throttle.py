"""The limit on invitation links that do not work (spec 002 T053; R9, FR-030):
20 failures an hour from one visitor address.

As in `throttle.py`, the attempt is reserved first, by one atomic upsert, so a
burst cannot get past the cap. Every answer but `invitation_invalid` gives its
attempt back. Each step is a short transaction of its own: a refused request
still counts.
"""

from __future__ import annotations

import logging

from api.security.throttle import Decision, origin_key, own_transaction

__all__ = ["INVITE_FAILURE_LIMIT", "refund", "reserve"]

log = logging.getLogger("api.invite_throttle")

INVITE_FAILURE_LIMIT = 20
_SCOPE = "invite_origin"


async def reserve(origin: str) -> Decision:
    row = await own_transaction(
        "select allowed, retry_after_seconds"
        " from app.throttle_check_and_count($1, $2, $3)",
        _SCOPE,
        origin_key(origin),
        INVITE_FAILURE_LIMIT,
    )
    if not row["allowed"]:
        # Refused attempts do not count past the cap.
        await refund(origin)
        return Decision(False, row["retry_after_seconds"], 0)
    return Decision(True, 0, 0)


async def refund(origin: str) -> None:
    """Never fails: the answer it follows is settled, and a person who has just
    joined must not be told otherwise. The attempt then counts for its hour."""
    try:
        await own_transaction(
            "select app.origin_attempt_refund($1, $2)", _SCOPE, origin_key(origin)
        )
    except Exception:
        log.exception("an invitation attempt could not be given back")

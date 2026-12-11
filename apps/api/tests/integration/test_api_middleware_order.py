"""The middleware runs in the order its comments claim (spec 001).

FastAPI runs the LAST-registered middleware FIRST, so the registration
order is the reverse of the execution order, and the two drift apart
silently: every comment still says "1., 2., 3." while the pipeline runs
backwards.

The pipeline is:

    request id -> log context -> rate limit -> transaction

which is what each stage needs from the ones around it:

* the request id is outside the limiter, so a THROTTLED response still
  carries one -- a 429 with no request id cannot be correlated with the log
  line that explains it;
* the log context is outside the limiter, so a throttled request is logged
  like any other;
* the transaction is INSIDE the limiter, so a throttled request never opens
  one: it is answered from the limiter alone, with no connection taken from
  the pool.

With the order reversed, every one of those was wrong: the throttled
response had no request id, it was not logged, and it had already taken a
database transaction before the rejection.
"""

from __future__ import annotations

import pytest


@pytest.fixture
def limiter_state():
    """A fresh limiter table, and the limit itself, for the duration."""
    from api import main

    main._hits.clear()
    original = main.RATE_LIMIT_PER_MINUTE
    main.RATE_LIMIT_PER_MINUTE = 3
    yield main
    main.RATE_LIMIT_PER_MINUTE = original
    main._hits.clear()


async def test_a_throttled_response_still_carries_a_request_id(
    client, limiter_state
) -> None:
    from api import main

    for _ in range(main.RATE_LIMIT_PER_MINUTE + 1):
        r = await client.get(
            "/tenant",
            headers={
                "X-Tenant-Id": "00000000-0000-0000-0000-000000000001",
                "X-Request-Id": "abc-123",
            },
        )
    assert r.status_code == 429, r.text
    # The request id middleware is OUTSIDE the limiter, so even the rejection
    # carries one.
    assert r.headers["X-Request-Id"] == "abc-123"


async def test_a_throttled_request_never_opens_a_transaction(
    client, limiter_state, monkeypatch
) -> None:
    """The transaction middleware is INSIDE the limiter."""
    from api import main

    opened: list[str] = []
    original = main.request_connection

    def _record(*args: object, **kwargs: object):
        opened.append("opened")
        return original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(main, "request_connection", _record)

    for _ in range(main.RATE_LIMIT_PER_MINUTE + 1):
        r = await client.get(
            "/tenant", headers={"X-Tenant-Id": "00000000-0000-0000-0000-000000000001"}
        )
    assert r.status_code == 429, r.text
    # The ADMITTED requests each opened one; the throttled one opened none.
    # With the transaction middleware outside the limiter, the rejected
    # request would have taken a connection before the rejection.
    assert len(opened) == main.RATE_LIMIT_PER_MINUTE


async def test_the_quota_is_per_caller_not_per_bearer_token(
    client, limiter_state
) -> None:
    """Changing the Authorization header must not buy a fresh quota.

    The header is unverified at the point the limiter runs, so keying on it
    would let one caller send a thousand requests -- each with a different
    `Authorization: Bearer junk-N` -- and never be throttled. The key is the
    client address, so every one of these requests shares one quota.
    """
    from api import main

    for i in range(main.RATE_LIMIT_PER_MINUTE + 1):
        r = await client.get(
            "/tenant",
            headers={
                "X-Tenant-Id": "00000000-0000-0000-0000-000000000001",
                "Authorization": f"Bearer junk-{i}",
            },
        )
    assert r.status_code == 429, r.text

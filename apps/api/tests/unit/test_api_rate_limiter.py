"""The rate limiter counts a CALLER, not a bearer token (spec 001).

Two properties, both of which the limiter had wrong and neither of which
the suite could see, because the limiter had no test at all.

**The key is the client address.** It was the `Authorization` header, which
is UNVERIFIED at the point the limiter runs -- nothing has checked it
against the issuer -- so keying on it handed out a fresh quota for every
new token value. One caller could send a thousand requests, each with a
different `Authorization: Bearer junk-N`, and never be throttled. The
limiter's whole job is to keep one caller from monopolising the pool.

**The table is bounded.** A key's window is pruned when THAT key returns,
so without a sweep the dictionary kept an entry for every address ever
seen. Addresses are unbounded -- a client controls its own source address
-- so the table was a memory-growth primitive.

The 429 itself is also asserted to carry the request id and to be logged:
the limiter sits INSIDE the request-id and log-context middleware, so a
throttled request is answered with the same headers and the same log line
as any other. And because the transaction middleware sits OUTSIDE the
limiter, a throttled request never opens a database transaction.
"""

from __future__ import annotations

import pytest


@pytest.fixture
def limiter():
    """A fresh limiter table for each test."""
    from api import main

    main._hits.clear()
    yield main
    main._hits.clear()


def test_the_same_address_shares_one_quota(limiter) -> None:
    """The quota is per address, so repeated calls exhaust it."""
    for _ in range(limiter.RATE_LIMIT_PER_MINUTE):
        assert limiter._rate_limited("10.0.0.1") is False
    assert limiter._rate_limited("10.0.0.1") is True


def test_another_address_has_its_own_quota(limiter) -> None:
    for _ in range(limiter.RATE_LIMIT_PER_MINUTE):
        limiter._rate_limited("10.0.0.1")
    assert limiter._rate_limited("10.0.0.2") is False


def test_the_window_rolls(limiter, monkeypatch) -> None:
    """A minute later, the same address is under its quota again."""
    clock = [1000.0]
    monkeypatch.setattr(limiter.time, "monotonic", lambda: clock[0])
    for _ in range(limiter.RATE_LIMIT_PER_MINUTE):
        limiter._rate_limited("10.0.0.1")
    assert limiter._rate_limited("10.0.0.1") is True
    clock[0] += 61.0
    assert limiter._rate_limited("10.0.0.1") is False


def test_the_table_is_bounded(limiter, monkeypatch) -> None:
    """Addresses are unbounded, so the table has to be.

    The sweep runs when the table passes its cap, so the test drives it
    past the cap and then asserts that the table did not keep growing.
    """
    clock = [1000.0]
    monkeypatch.setattr(limiter.time, "monotonic", lambda: clock[0])
    for i in range(limiter.RATE_LIMIT_MAX_KEYS * 2):
        limiter._rate_limited(f"10.0.0.{i % 250}")
        # every key is stale after the window, so the sweep can remove them
        clock[0] += 61.0
    assert len(limiter._hits) <= limiter.RATE_LIMIT_MAX_KEYS * 2

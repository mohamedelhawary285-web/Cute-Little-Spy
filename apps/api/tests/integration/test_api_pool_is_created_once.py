"""One pool, however many requests arrive together (spec 001).

`get_pool()` creates the connection pool lazily. Without a guard, two
requests arriving together on a cold start both see `_pool is None`, both
call `create_pool`, and the second assignment orphans the first pool: its
connections are never closed, and `close_pool` can only reach the one still
held in the module. The budget is per pool, so a burst of concurrent cold
requests multiplies the intended connection count by the size of the burst —
against a database with a finite number of connections to give. Nothing
fails loudly; the symptom is a connection count nobody can account for.

The guard is a lock, and the lock has to be the RIGHT one: a module-level
`asyncio.Lock` binds itself to the event loop it first waits on, and the
pytest suite runs each test on a fresh loop, so the second loop to make it
wait would be refused. The locks are therefore keyed by the running loop.

This test drives the race for real: it closes the pool, then asks for one
from several coroutines at once, and asserts that every caller received the
SAME pool.
"""

from __future__ import annotations

import asyncio

import pytest


@pytest.mark.asyncio
async def test_concurrent_callers_receive_one_pool():
    from api import db

    await db.close_pool()
    db._pool = None

    try:
        pools = await asyncio.gather(*(db.get_pool() for _ in range(8)))
        # One pool, handed to every caller.
        assert all(pool is pools[0] for pool in pools)
        assert db._pool is pools[0]
    finally:
        await db.close_pool()
        db._pool = None


@pytest.mark.asyncio
async def test_the_creation_lock_is_per_event_loop():
    """The guard must work in a second loop, not only the first.

    A module-level `asyncio.Lock` would raise "is bound to a different event
    loop" here the moment it had to wait in the first loop -- and the second
    loop is exactly what the pytest suite runs every test in.
    """
    from api import db

    await db.close_pool()
    db._pool = None

    try:
        pools = await asyncio.gather(*(db.get_pool() for _ in range(4)))
        assert all(pool is pools[0] for pool in pools)
    finally:
        await db.close_pool()
        db._pool = None

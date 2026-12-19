"""The long-running `q_analysis` consumer (spec 010 T097; FR-027, SC-006).

`compute_analysis.handle_once` already owns the retry contract for ONE message
-- parse, compute, retry, dead-letter, always terminal. This module is only the
loop around it: a deployment needs something consuming the queue
UNATTENDED, or an approval marks a snapshot stale and nothing ever recomputes
it (the V7 PARTIAL T097 closes).

Two processes are already safe: `pgmq`'s visibility timeout keeps one message
from two readers while it is being handled, and `app.analysis_compute` clears
`stale_at` only when `stale_gen` has not moved, re-enqueueing itself otherwise.
So this deliberately runs ONE consumer per process with no parallelism -- more
would not add correctness, only contention.

The loop must survive what `handle_once` cannot see: the connection dropping,
or Postgres restarting under it. Those are caught, logged, backed off
exponentially (capped), and reconnected; a bad cycle never exits the process
and never hot-spins.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
from typing import Any

import asyncpg

from worker.jobs.compute_analysis import Outcome, handle_once

__all__ = ["main", "run"]

log = logging.getLogger("worker")

DEFAULT_DSN = "postgresql://postgres:postgres@localhost:54322/postgres"

#: Reconnect backoff: doubles from here to the cap.
INITIAL_BACKOFF = 1.0
MAX_BACKOFF = 30.0

#: One "still alive" line a minute, never carrying a payload or a tenant name.
HEARTBEAT_SECONDS = 60.0

#: Connection-level failures, not SQL errors: a dropped socket, a killed
#: backend, or Postgres not listening yet.
_CONNECTION_ERRORS: tuple[type[BaseException], ...] = (
    asyncpg.InterfaceError,
    asyncpg.exceptions.ConnectionDoesNotExistError,
    asyncpg.exceptions.ConnectionFailureError,
    OSError,
    ConnectionError,
)


async def run(
    stop: asyncio.Event, *, dsn: str | None = None, idle_sleep: float = 1.0
) -> None:
    """Consume `q_analysis` until `stop` is set.

    Owns exactly one connection. An idle queue waits up to `idle_sleep` (waking
    early on `stop`); a backlog is drained without waiting; a lost connection
    backs off and reconnects. Returns only on a stop, and closes its connection
    before it does.
    """
    dsn = dsn or os.environ.get("SUPABASE_DB_URL", DEFAULT_DSN)
    loop = asyncio.get_running_loop()
    backoff = INITIAL_BACKOFF
    conn: Any = None
    last_heartbeat = loop.time()

    try:
        while not stop.is_set():
            try:
                if conn is None or conn.is_closed():
                    conn = await asyncpg.connect(dsn, statement_cache_size=0)
                    backoff = INITIAL_BACKOFF
                    log.info("worker: connected to the database")

                result = await handle_once(conn)

                if result.outcome is Outcome.IDLE:
                    # Wake immediately on stop; otherwise this is the only
                    # place the loop rests.
                    with contextlib.suppress(asyncio.TimeoutError):
                        await asyncio.wait_for(stop.wait(), timeout=idle_sleep)
                else:
                    # A backlog drains at full speed: no sleep between
                    # messages, which is also what the backlog test measures.
                    log.info(
                        "worker: msg_id=%s outcome=%s",
                        result.msg_id,
                        result.outcome.value,
                    )

                now = loop.time()
                if now - last_heartbeat >= HEARTBEAT_SECONDS:
                    last_heartbeat = now
                    log.info("worker: alive")
            except _CONNECTION_ERRORS as exc:
                # Never the DSN or the server's message: the exception type is
                # enough to diagnose a lost connection from a log.
                log.warning(
                    "worker: database connection lost (%s); reconnecting in %.1fs",
                    type(exc).__name__,
                    backoff,
                )
                if conn is not None:
                    with contextlib.suppress(Exception):
                        await conn.close()
                conn = None
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=backoff)
                backoff = min(backoff * 2, MAX_BACKOFF)
    finally:
        if conn is not None and not conn.is_closed():
            await conn.close()


def _install_stop_handlers(stop: asyncio.Event) -> None:
    """SIGINT/SIGTERM set `stop`, where the platform allows it.

    Windows has no `loop.add_signal_handler` (NotImplementedError); there,
    SIGINT surfaces as KeyboardInterrupt, which `main` catches. SIGTERM on
    Windows is best-effort and no worse than not installing anything.
    """
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError, ValueError):
            pass


def main() -> None:
    """The console entry point (`worker = worker.main:main`)."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    stop = asyncio.Event()

    async def _serve() -> None:
        _install_stop_handlers(stop)
        await run(stop)

    try:
        asyncio.run(_serve())
    except KeyboardInterrupt:
        # Windows' SIGINT path: asyncio.run cancels the task, whose finally
        # closes the connection. A shutdown is not an error.
        log.info("worker: interrupted, stopping")


if __name__ == "__main__":
    main()

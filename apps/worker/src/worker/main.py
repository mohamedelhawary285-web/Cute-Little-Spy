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

from worker.jobs.compute_analysis import (
    VISIBILITY_TIMEOUT,
    Outcome,
    Result,
    handle_once,
)

__all__ = ["main", "run"]

log = logging.getLogger("worker")

DEFAULT_DSN = "postgresql://postgres:postgres@localhost:54322/postgres"

#: Reconnect backoff: doubles from here to the cap.
INITIAL_BACKOFF = 1.0
MAX_BACKOFF = 30.0

#: One "still alive" line a minute, never carrying a payload or a tenant name.
HEARTBEAT_SECONDS = 60.0

#: THE INVARIANT: `statement_timeout` is the server-side bound on one cycle and
#: it MUST stay under `VISIBILITY_TIMEOUT` (120 s, compute_analysis). If a
#: compute outlives its visibility, pgmq hands the same message to a second
#: worker while the first is still running it -- two computes, one message. The
#: client `command_timeout` sits just above the server bound as a backstop for a
#: server that stops answering altogether.
STATEMENT_TIMEOUT_MS = 90_000
LOCK_TIMEOUT_MS = 10_000
COMMAND_TIMEOUT_S = 95.0

if STATEMENT_TIMEOUT_MS / 1000 >= VISIBILITY_TIMEOUT:
    raise RuntimeError(
        "statement_timeout must stay below pgmq's visibility timeout, or one "
        "message is computed twice"
    )

#: On shutdown the in-flight cycle gets this long to finish before it is
#: cancelled. A cancelled message is not lost: pgmq keeps it invisible only
#: until its visibility timeout, then redelivers it (at-least-once).
SHUTDOWN_GRACE_S = 30.0

#: A close waits on the server; if the peer is gone, terminate instead.
CLOSE_TIMEOUT_S = 5.0

#: Connection-level failures, not SQL errors: a dropped socket, a killed
#: backend, or Postgres restarting / refusing connections while it comes up.
_CONNECTION_ERRORS: tuple[type[BaseException], ...] = (
    asyncpg.InterfaceError,
    asyncpg.exceptions.ConnectionDoesNotExistError,
    asyncpg.exceptions.ConnectionFailureError,
    asyncpg.exceptions.CannotConnectNowError,  # 57P03: starting up / shutting down
    asyncpg.exceptions.AdminShutdownError,  # 57P01: administrator command
    asyncpg.exceptions.CrashShutdownError,  # 57P02
    asyncpg.exceptions.TooManyConnectionsError,  # 53300
    OSError,
    ConnectionError,
)


async def _close(conn: Any) -> None:
    """Close without trusting the peer to answer.

    A graceful close waits on the server, so a dead or wedged connection would
    hang both recovery and shutdown. After the deadline the connection is
    terminated locally -- no server round trip.
    """
    if conn is None:
        return
    try:
        await asyncio.wait_for(conn.close(), timeout=CLOSE_TIMEOUT_S)
    except Exception:  # noqa: BLE001 - timeout or an already-broken socket
        with contextlib.suppress(Exception):
            conn.terminate()


async def _recover(conn: Any, stop: asyncio.Event, backoff: float) -> float:
    """Close, wait out the backoff (or a stop), and return the next backoff."""
    await _close(conn)
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(stop.wait(), timeout=backoff)
    return min(backoff * 2, MAX_BACKOFF)


async def _reap(task: asyncio.Future, stopping: asyncio.Future, conn: Any) -> None:
    """End both children, bounded, whatever they are doing.

    At worst about 2 x CLOSE_TIMEOUT_S. Cancelling a handler is not enough:
    its compute runs in a transaction, so the cancellation cleanup is a
    ROLLBACK round trip. If the server does not answer, terminate the
    connection -- the transaction rolls back server-side and pgmq redelivers
    the message after its visibility timeout (at-least-once), so nothing is
    lost.
    """
    for pending in (task, stopping):
        if not pending.done():
            pending.cancel()

    done, _ = await asyncio.wait({task}, timeout=CLOSE_TIMEOUT_S)
    if task not in done:
        conn.terminate()
        # terminate() aborts the transport, but a handler's own cleanup (a
        # sleep, a shielded await) is not tied to it: cancel again.
        task.cancel()
        done, _ = await asyncio.wait({task}, timeout=CLOSE_TIMEOUT_S)
        if task not in done:
            # Reachable only by a cancellation-resistant handler, NOT by
            # handle_once: every await it makes is an asyncpg call, and once
            # the transport is aborted each pending and later call fails at
            # once (ConnectionDoesNotExistError). The real handler finishing
            # is what test_stop_cancels_a_blocked_cycle_after_the_grace shows.
            log.warning("worker: handler cleanup did not finish; abandoning it")
    if task.done():
        await asyncio.gather(task, return_exceptions=True)
    await asyncio.gather(stopping, return_exceptions=True)


async def _next_message(conn: Any, stop: asyncio.Event) -> Result | None:
    """`handle_once`, but a stop can end it after `SHUTDOWN_GRACE_S`.

    A cycle that finishes inside the grace returns its `Result`. One still
    running after it is cancelled and `None` is returned so the caller can
    exit: the message stays invisible until its visibility timeout and is then
    redelivered, so nothing is lost.
    """
    task = asyncio.ensure_future(handle_once(conn))
    stopping = asyncio.ensure_future(stop.wait())
    try:
        done, _ = await asyncio.wait(
            {task, stopping}, return_when=asyncio.FIRST_COMPLETED
        )
        if task not in done:
            done, _ = await asyncio.wait({task}, timeout=SHUTDOWN_GRACE_S)
        if task in done:
            return task.result()
        log.info(
            "worker: in-flight cycle cancelled after %ss; pgmq redelivers it",
            SHUTDOWN_GRACE_S,
        )
        return None
    finally:
        # The cleanup is bounded but it runs in a finally, so a SECOND
        # cancellation (SIGTERM then Ctrl-C) must not skip it: cancelling the
        # task that is waiting does not cancel the task being waited on.
        # Finish the bounded reap, then re-raise. The loop cannot spin: every
        # iteration awaits the reaper, which is bounded by construction.
        reaper = asyncio.ensure_future(_reap(task, stopping, conn))
        cancelled = False
        while not reaper.done():
            try:
                await asyncio.shield(reaper)
            except asyncio.CancelledError:
                cancelled = True  # finish the bounded cleanup first
        current = asyncio.current_task()
        if cancelled or (current is not None and current.cancelling()):
            raise asyncio.CancelledError


async def run(
    stop: asyncio.Event, *, dsn: str | None = None, idle_sleep: float = 1.0
) -> None:
    """Consume `q_analysis` until `stop` is set.

    Owns exactly one connection. An idle queue waits up to `idle_sleep` (waking
    early on `stop`); a backlog is drained without waiting; a lost connection
    backs off until `MAX_BACKOFF` and is reconnected. Returns only on a stop,
    and closes its connection before it does.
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
                    conn = await asyncpg.connect(
                        dsn,
                        statement_cache_size=0,
                        command_timeout=COMMAND_TIMEOUT_S,
                        server_settings={
                            "statement_timeout": str(STATEMENT_TIMEOUT_MS),
                            "lock_timeout": str(LOCK_TIMEOUT_MS),
                        },
                    )
                    log.info("worker: connected to the database")

                result = await _next_message(conn, stop)
                if result is None:
                    break  # cancelled on shutdown after the grace period
                # Only a COMPLETED cycle resets the backoff. Resetting at
                # connect would cap the wait at INITIAL_BACKOFF forever when
                # every cycle fails: reconnect, fail, reconnect, fail.
                backoff = INITIAL_BACKOFF

                if result.outcome is Outcome.IDLE:
                    # Wake immediately on stop; otherwise this is the only
                    # place the loop rests.
                    with contextlib.suppress(asyncio.TimeoutError):
                        await asyncio.wait_for(stop.wait(), timeout=idle_sleep)
                else:
                    # A backlog drains at full speed: no sleep between
                    # messages, which is what the backlog test measures.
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
                backoff = await _recover(conn, stop, backoff)
                conn = None
            except Exception as exc:  # noqa: BLE001 - last resort: never die, never spin
                # NOT BaseException: CancelledError and KeyboardInterrupt must
                # still stop the loop. Anything else is logged by TYPE only.
                log.warning(
                    "worker: unexpected %s; reconnecting in %.1fs",
                    type(exc).__name__,
                    backoff,
                )
                backoff = await _recover(conn, stop, backoff)
                conn = None
    finally:
        await _close(conn)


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

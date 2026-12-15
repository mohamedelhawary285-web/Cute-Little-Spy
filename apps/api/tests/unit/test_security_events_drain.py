"""`security_events.drain()` returns whatever `_pending` holds.

A write task that has just finished stays in `_pending` until its
`_pending.discard` callback runs on the next loop iteration. `gather` of a done
task returns without yielding, so the old `while _pending: await gather(...)`
never let that callback run and spun at 100% CPU: the CI py-test hang, caught
by faulthandler in a fixture teardown. A task of another, closed loop made
the old loop raise instead. These tests recreate each state and check a live
write is still awaited.
"""

from __future__ import annotations

import asyncio

import pytest

from api.security import security_events


@pytest.fixture(autouse=True)
def clean_pending():
    saved = set(security_events._pending)
    security_events._pending.clear()
    yield
    security_events._pending.clear()
    security_events._pending.update(saved)


async def _noop() -> None:
    return None


def _closed_loop_task(run: bool) -> asyncio.Task[None]:
    """A task whose loop is closed and whose discard never ran. Built in a
    worker thread: a second loop cannot run inside the test's running one."""
    other = asyncio.new_event_loop()
    try:
        task = other.create_task(_noop())
        if run:
            other.run_until_complete(task)
    finally:
        other.close()
    return task


async def _task_of_a_closed_loop(*, run: bool) -> asyncio.Task[None]:
    return await asyncio.to_thread(_closed_loop_task, run)


async def test_a_just_finished_task_whose_discard_is_queued() -> None:
    task = asyncio.get_running_loop().create_task(_noop())
    task.add_done_callback(security_events._pending.discard)
    security_events._pending.add(task)
    await asyncio.sleep(0)  # the task finishes; its discard is only queued
    assert task.done() and task in security_events._pending

    await asyncio.wait_for(security_events.drain(), timeout=5)

    assert not security_events._pending


async def test_a_done_task_of_a_closed_loop_does_not_hang_drain() -> None:
    stranded = await _task_of_a_closed_loop(run=True)
    assert stranded.done()
    security_events._pending.add(stranded)

    await asyncio.wait_for(security_events.drain(), timeout=5)

    assert not security_events._pending


async def test_an_unfinished_task_of_a_closed_loop_is_dropped(caplog) -> None:
    orphan = await _task_of_a_closed_loop(run=False)
    assert not orphan.done()
    orphan._log_destroy_pending = False  # it never ran, by design
    orphan.get_coro().close()
    security_events._pending.add(orphan)

    await asyncio.wait_for(security_events.drain(), timeout=5)

    assert not security_events._pending
    assert "closed loop" in caplog.text


async def test_a_live_write_is_still_awaited() -> None:
    finished = asyncio.Event()

    async def write() -> None:
        await asyncio.sleep(0.05)
        finished.set()

    task = asyncio.get_running_loop().create_task(write())
    security_events._pending.add(task)
    task.add_done_callback(security_events._pending.discard)

    await asyncio.wait_for(security_events.drain(), timeout=5)

    assert finished.is_set()
    assert not security_events._pending

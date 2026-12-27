"""Recording refusals in `security_events`, off the response path (spec 001
T045, T046; FR-046, FR-046a, FR-047, FR-048, FR-049).

A refusal point NOTES its event on the request (`note_refusal`, `note_probe`);
nothing is written while the request is being answered. Once the response is
decided, the request middleware calls `dispatch`, which hands the notes to a
background task that writes them in its OWN short transaction -- never the
caller's, which may be rolled back -- as `security_event_writer` (migration
0053, decision D57). Two consequences FR-049 requires, both by construction:

- recording a refusal cannot change the refusal: a write failure is logged and
  swallowed, and the response has already been built;
- the write is not on the response path, so a refused call is not made
  distinguishable from an accepted one by timing.

The four refusal points of FR-046a, and the only four:

    not_a_member   active_tenant: no membership in the named tenant -- recorded
                   even when the tenant does not exist (FR-047)
    role_refused   require_role
    out_of_scope   require_scope
    cross_tenant_* a `RecordNotFound` for an id; `audit.record_id_probe` decides
                   AFTER the response whether the id lives in another tenant,
                   so the response never branches on it (FR-003a)

The data store refuses by returning nothing and reports nothing itself; these
are the complete set. None of them touches the targeted tenant's `audit_log`
(FR-048), and no tenant-facing route reads `security_events`.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi import Request
from py_core.services import session_service

from api.security.client_address import client_ip

__all__ = [
    "RefusalKind",
    "dispatch",
    "drain",
    "drain_tasks",
    "note_probe",
    "note_refusal",
    "note_session",
]

log = logging.getLogger("api.security_events")

RefusalKind = str  # one of _KINDS
_KINDS = frozenset({"not_a_member", "role_refused", "out_of_scope"})

#: Background writes still running. Held so they are not garbage-collected
#: mid-flight, and so a test (or shutdown) can wait for them with `drain`.
_pending: set[asyncio.Task[None]] = set()


@dataclass(frozen=True, slots=True)
class _Refusal:
    kind: str
    target_tenant: UUID | None


@dataclass(frozen=True, slots=True)
class _Probe:
    acting_tenant: UUID
    table: str
    entity_id: UUID
    write: bool


@dataclass(frozen=True, slots=True)
class _Session:
    """A sign-in outcome (FR-019): `actor`/`aal` when started, `reason` when
    refused. Never an address."""

    started: bool
    actor: UUID | None = None
    aal: str | None = None
    reason: str | None = None


def _notes(request: Request) -> list[Any]:
    notes = getattr(request.state, "security_events", None)
    if notes is None:
        notes = []
        request.state.security_events = notes
    return notes


def note_refusal(
    request: Request, kind: RefusalKind, *, target_tenant: UUID | None
) -> None:
    """Note a refusal for recording after the response. Never raises."""
    if kind not in _KINDS:
        raise ValueError(f"unknown refusal kind {kind!r}")
    _notes(request).append(_Refusal(kind, target_tenant))


def note_probe(
    request: Request, *, acting_tenant: UUID, table: str, entity_id: UUID, write: bool
) -> None:
    """Note an identifier that was not found in the acting tenant.

    Whether it was a probe -- the id exists in ANOTHER tenant -- is decided by
    the database after the response, so nothing on the response path knows.
    """
    _notes(request).append(_Probe(acting_tenant, table, entity_id, write))


def note_session(
    request: Request,
    *,
    actor: UUID | None = None,
    aal: str | None = None,
    reason: str | None = None,
) -> None:
    """Note a sign-in outcome: started (`actor`, `aal`) or refused (`reason`).

    Written after the response like a refusal, so recording a sign-in cannot
    change or time its answer (migration 0054, D57).
    """
    if (actor is None) == (reason is None):
        raise ValueError("a session note is either started (actor) or refused (reason)")
    _notes(request).append(_Session(actor is not None, actor, aal, reason))


def _client_ip(request: Request) -> str | None:
    # R2: the verified visitor address, not the web container's.
    return client_ip(request)


def _route_template(request: Request) -> str:
    """The matched route's template (`/regions/{id}`), never the raw path, so
    an identifier is recorded once, in `entity_id`, and not inside `route`."""
    route = request.scope.get("route")
    return getattr(route, "path", None) or request.url.path


def dispatch(request: Request) -> None:
    """Hand any noted events to a background write. Called once per request,
    after the response is decided and the request's transaction has closed."""
    notes = getattr(request.state, "security_events", None)
    if not notes:
        return
    request.state.security_events = []
    actor = getattr(request.state, "user_id", None)
    context = {
        "actor": UUID(str(actor)) if actor else None,
        "route": _route_template(request)[:500],
        "method": request.method.upper(),
        "ip": _client_ip(request),
        "request_id": getattr(request.state, "request_id", None),
    }
    task = asyncio.get_running_loop().create_task(_write(list(notes), context))
    _pending.add(task)
    task.add_done_callback(_pending.discard)


async def drain() -> None:
    """Wait for every background write to finish. For tests and shutdown."""
    await drain_tasks(_pending, "security-event writes")


async def drain_tasks(pending: set[asyncio.Task[None]], what: str) -> None:
    """Wait for the tasks of `pending`, which their done callback empties.

    Only tasks of the running loop that are still running are awaited. A task
    that has just finished is still in `pending` until its `discard` callback
    runs on the next loop iteration; gathering it returns at once without
    yielding, so the callback never ran and `while pending` spun forever (the
    CI py-test hang). A task of another, closed loop can never finish here,
    and gathering it raises. Both are dropped instead of awaited.
    """
    loop = asyncio.get_running_loop()
    while True:
        live = [t for t in list(pending) if not t.done() and t.get_loop() is loop]
        stale = pending.difference(live)
        if stale:
            pending.difference_update(stale)
            orphaned = sum(1 for t in stale if not t.done())
            if orphaned:
                log.warning("dropped %d %s of a closed loop", orphaned, what)
        if not live:
            return
        await asyncio.gather(*live, return_exceptions=True)


async def _write(notes: list[Any], ctx: dict[str, Any]) -> None:
    from api.db import get_pool

    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute("set local role security_event_writer")
                for note in notes:
                    if isinstance(note, _Refusal):
                        await conn.execute(
                            "select audit.write_security_event($1, $2, $3, $4, $5,"
                            " null, null, $6::inet, $7)",
                            ctx["actor"],
                            note.target_tenant,
                            note.kind,
                            ctx["route"],
                            ctx["method"],
                            ctx["ip"],
                            ctx["request_id"],
                        )
                    elif isinstance(note, _Session):
                        if note.started:
                            await session_service.record_started(
                                conn,
                                actor=note.actor,
                                aal=note.aal or "aal1",
                                ip=ctx["ip"],
                                request_id=ctx["request_id"],
                            )
                        else:
                            await session_service.record_refused(
                                conn,
                                reason=note.reason,
                                ip=ctx["ip"],
                                request_id=ctx["request_id"],
                            )
                    else:
                        await conn.execute(
                            "select audit.record_id_probe($1, $2, $3, $4, $5, $6, $7,"
                            " $8::inet, $9)",
                            ctx["actor"],
                            note.acting_tenant,
                            note.table,
                            note.entity_id,
                            note.write,
                            ctx["route"],
                            ctx["method"],
                            ctx["ip"],
                            ctx["request_id"],
                        )
    except Exception:  # noqa: BLE001 -- FR-049: recording never changes a refusal
        log.warning(
            "security event write failed (request_id=%s); the refusal stands",
            ctx.get("request_id"),
            exc_info=True,
        )

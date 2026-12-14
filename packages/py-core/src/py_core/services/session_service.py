"""Sign-in outcomes in `platform_audit_log` (spec 001 T057; FR-019).

`session.started` carries the session's assurance level (`metadata.aal`) and
its person; `session.refused` carries a closed reason and NOTHING that names
anyone -- not the address, and not an actor, since naming one would confirm the
address has an account (FR-021c). `audit.record_session` (migration 0054)
enforces both shapes; this module only chooses which to write.

The caller runs these as `security_event_writer`, in a short transaction of its
own after the response is decided (D57), exactly like a refusal record.
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from py_core.repositories.base import Connection

__all__ = ["RefusalReason", "record_refused", "record_started"]

RefusalReason = Literal["invalid_credentials", "rate_limited", "provider_unavailable"]


async def record_started(
    conn: Connection,
    *,
    actor: UUID,
    aal: str,
    ip: str | None = None,
    request_id: str | None = None,
) -> None:
    await conn.execute(
        "select audit.record_session('session.started', $1, $2, null, $3::inet, $4)",
        actor,
        aal,
        ip,
        request_id,
    )


async def record_refused(
    conn: Connection,
    *,
    reason: RefusalReason,
    ip: str | None = None,
    request_id: str | None = None,
) -> None:
    await conn.execute(
        "select audit.record_session('session.refused', null, null, $1, $2::inet, $3)",
        reason,
        ip,
        request_id,
    )

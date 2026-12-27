"""Invitations: send, list, send again, revoke (spec 002 FR-014 to FR-022).

Every change writes one audit entry in the caller's transaction, with ids, the
role and a count, never the address or the link secret (FR-023, FR-047).

What the database decides stays there and its errors pass through untouched:
an address that is a member (`P0026`), planned regions (`P0027`), one live
invitation per address (`23505`), and which tenant the caller may write to
(row-level security). This module adds what only the workflow knows: who may
deal with an Owner invitation, which status allows which action, and the limit
of 50 emails an hour.

The secret is made here, returned once in `Issued`, and stored as a hash only.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from py_core.domain.audit_actions import is_audit_action
from py_core.repositories.base import Connection, RecordNotFound, TenantRepository

__all__ = [
    "EmailLimit",
    "InvitationService",
    "Issued",
    "NotAllowedNow",
    "OwnerOnly",
]

#: data-model.md "Status": worked out, never stored, first match wins.
_STATUS = """case
    when i.superseded_by is not null then 'superseded'
    when i.accepted_at is not null then 'accepted'
    when i.revoked_at is not null then 'revoked'
    when i.expired_at is not null or i.expires_at <= now() then 'expired'
    else 'pending' end"""

#: The administrator's view. An address erased with its account (0052) counts
#: as erased too: its placeholder is nobody's address. A send that was cut off
#: never reports back, so after two minutes it counts as failed (R8).
_SELECT = f"""
    select i.id, i.email, i.role::text as role, i.pending_assignments::text as regions,
           {_STATUS} as status, i.locale,
           case when i.email_status = 'sending'
                     and i.email_status_at < now() - interval '2 minutes'
                then 'failed' else i.email_status end as email_status,
           i.invited_by, p.full_name as invited_by_name, i.expires_at, i.accepted_at,
           i.revoked_at, i.superseded_by, i.skipped_regions,
           (i.email_erased_at is not null or i.email like '%@erased.invalid') as email_erased,
           i.created_at
      from public.invitations i
      left join public.profiles p on p.user_id = i.invited_by
"""


class OwnerOnly(Exception):
    """Only an Owner deals with an Owner invitation (FR-014)."""


class NotAllowedNow(Exception):
    """The invitation's status does not allow this action."""


class EmailLimit(Exception):
    """The tenant sent its 50 emails of this hour (FR-022)."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("the hourly limit of invitation emails is reached")
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class Issued:
    """A new invitation, and what its email needs."""

    invitation: dict[str, Any] = field(repr=False)
    token: str = field(repr=False)
    tenant_name: str
    inviter_name: str | None


def _view(row: Any) -> dict[str, Any]:
    view = dict(row)
    view["pending_assignments"] = json.loads(view.pop("regions"))
    return view


class InvitationRepository(TenantRepository):
    table = "invitations"

    async def get(self, entity_id: UUID, *, for_write: bool = False) -> Any:
        row = await self.conn.fetchrow(
            f"{_SELECT} where i.tenant_id = $1 and i.id = $2"
            + (" for update of i" if for_write else ""),
            self.tenant_id,
            entity_id,
        )
        if row is None:
            raise RecordNotFound(self.table, entity_id, self.tenant_id, write=for_write)
        return row


class InvitationService:
    """The invitations of one acting tenant, on the caller's connection."""

    def __init__(self, conn: Connection, tenant_id: UUID) -> None:
        self.conn = conn
        self.tenant_id = tenant_id
        self.repo = InvitationRepository(conn, tenant_id)

    async def list(
        self,
        *,
        limit: int,
        status: str | None = None,
        after: tuple[datetime, UUID] | None = None,
    ) -> list[dict[str, Any]]:
        """Newest first, on a total order, so paging neither skips nor repeats."""
        created, row_id = after or (None, None)
        rows = await self.conn.fetch(
            f"{_SELECT} where i.tenant_id = $1"
            f" and ($2::text is null or {_STATUS} = $2)"
            " and ($3::timestamptz is null or (i.created_at, i.id) < ($3, $4::uuid))"
            " order by i.created_at desc, i.id desc limit $5",
            self.tenant_id,
            status,
            created,
            row_id,
            limit,
        )
        return [_view(row) for row in rows]

    async def create(
        self,
        *,
        email: str,
        role: str,
        locale: str | None,
        regions: list[dict[str, Any]],
        actor_role: str,
    ) -> Issued:
        self._owner_rule(role, actor_role)
        wait = await self._send_wait()
        if wait:
            raise EmailLimit(wait)
        issued = await self._insert(email.strip().lower(), role, locale, regions)
        await self._audit(
            "invitation.created",
            issued.invitation["id"],
            {"role": role, "regions": len(regions)},
        )
        return issued

    async def resend(self, invitation_id: UUID, *, actor_role: str) -> Issued:
        """Replace the invitation. Revoke, insert, then name the replacement:
        the unique index and the foreign key allow no other order (R7)."""
        # The counter's lock before the row's, as `create` takes them: its
        # trigger stamps expired rows. The other order could deadlock.
        wait = await self._send_wait()
        old = await self._for_change(invitation_id, actor_role, "pending", "expired")
        if wait:
            raise EmailLimit(wait)
        await self._update(invitation_id, "revoked_at = now()")
        regions = await self._still_there(json.loads(old["regions"]))
        issued = await self._insert(old["email"], old["role"], old["locale"], regions)
        new_id = issued.invitation["id"]
        await self._update(invitation_id, "superseded_by = $3", new_id)
        await self._audit(
            "invitation.resent",
            new_id,
            {
                "role": old["role"],
                "regions": len(regions),
                "replaces": str(invitation_id),
            },
        )
        return issued

    async def revoke(self, invitation_id: UUID, *, actor_role: str) -> None:
        old = await self._for_change(invitation_id, actor_role, "pending")
        await self._update(invitation_id, "revoked_at = now()")
        await self._audit("invitation.revoked", invitation_id, {"role": old["role"]})

    # -- the parts ----------------------------------------------------------

    @staticmethod
    def _owner_rule(role: str, actor_role: str) -> None:
        if role == "owner" and actor_role != "owner":
            raise OwnerOnly

    async def _for_change(
        self, invitation_id: UUID, actor_role: str, *statuses: str
    ) -> Any:
        """The locked row, when this person may change it in its status."""
        row = await self.repo.get(invitation_id, for_write=True)
        self._owner_rule(row["role"], actor_role)
        # An erased address is nobody's: there is nothing to send to (FR-047).
        if row["status"] not in statuses or row["email_erased"]:
            raise NotAllowedNow
        return row

    async def _send_wait(self) -> int:
        """Seconds until the next email may go, 0 for now. Takes the tenant's
        lock until the transaction ends, so two requests cannot both be the
        fiftieth."""
        return await self.conn.fetchval(
            "select app.invitation_send_wait($1)", self.tenant_id
        )

    async def _still_there(self, regions: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Without the regions deleted since: the person joins without them, so
        they must not stop the invitation from being sent again either."""
        if not regions:
            return []
        found = await self.conn.fetch(
            "select id from public.regions where tenant_id = $1 and id = any($2::uuid[])",
            self.tenant_id,
            [UUID(r["region_id"]) for r in regions],
        )
        known = {str(row["id"]) for row in found}
        return [r for r in regions if str(UUID(r["region_id"])) in known]

    async def _insert(
        self, email: str, role: str, locale: str | None, regions: list[dict[str, Any]]
    ) -> Issued:
        tenant = await self.conn.fetchrow(
            "select name, default_locale from public.tenants where id = $1",
            self.tenant_id,
        )
        token = secrets.token_urlsafe(32)
        new_id = await self.conn.fetchval(
            "insert into public.invitations (tenant_id, email, role, token_hash,"
            " pending_assignments, locale, expires_at)"
            " values ($1, $2, $3::app.member_role, $4, $5::jsonb, $6,"
            " now() + interval '7 days') returning id",
            self.tenant_id,
            email,
            role,
            hashlib.sha256(token.encode()).digest(),
            json.dumps(regions),
            locale or tenant["default_locale"],
        )
        row = await self.repo.get(new_id)
        return Issued(_view(row), token, tenant["name"], row["invited_by_name"])

    async def _update(self, invitation_id: UUID, change: str, *args: Any) -> None:
        """`change` is a fragment written in this class. Row-level security
        refuses by matching nothing, which must not pass for a change."""
        done = await self.conn.execute(
            f"update public.invitations set {change} where tenant_id = $1 and id = $2",
            self.tenant_id,
            invitation_id,
            *args,
        )
        if not done.endswith(" 1"):
            raise RecordNotFound(
                self.repo.table, invitation_id, self.tenant_id, write=True
            )

    async def _audit(
        self, action: str, entity_id: UUID, metadata: dict[str, Any]
    ) -> None:
        if not is_audit_action(action):  # a programming error, never input
            raise ValueError(f"{action!r} is not in the audit-action registry")
        await self.conn.execute(
            "select audit.write($1, $2, 'invitation', $3, $4::jsonb)",
            self.tenant_id,
            action,
            entity_id,
            json.dumps(metadata),
        )

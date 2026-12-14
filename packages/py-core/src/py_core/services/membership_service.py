"""Membership reads and writes (spec 001 T064, T065, T073; FR-028..FR-030, FR-039).

**Every change writes exactly one audit row in the same transaction as the
change** (FR-039), through `audit.write`, with an action from the closed
registry (`py_core.domain.audit_actions`). The connection handed in is the
caller's: on the request path it is the one per-request transaction acting as
the caller under RLS, so a refusal anywhere rolls back both the change and its
audit row together.

**The guards live in the database, not here.** `app.tg_membership_change_guard`
raises `P0001` for the last owner and `42501` for an admin acting on an owner;
`app.tg_membership_no_platform_admin` raises `P0005`. This module lets those
errors propagate untouched -- the API maps SQLSTATEs to problem slugs in one
place -- and never re-implements a guard in Python, where it could drift from
the one that actually holds (Principle VI).

**Members are addressed by `user_id`.** `TenantRepository.get` looks up by the
row id, so `MembershipRepository.get_by_user` is the `(tenant_id, user_id)`
twin, with the same single refusal path: a miss is `RecordNotFound` whatever
the cause, and nothing here asks whether the person belongs to another tenant.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from py_core.domain.audit_actions import is_audit_action
from py_core.repositories.base import Connection, RecordNotFound, TenantRepository

__all__ = ["MembershipRepository", "MembershipService"]

#: What a member listing shows. Never an email (contract §2.4; FR-048's spirit:
#: the address is the user's own, read through `/me`, not a tenant's to list).
_MEMBER_SELECT = """
    select m.id, m.user_id, m.role::text as role, p.full_name, m.created_at
      from public.memberships m
      left join public.profiles p on p.user_id = m.user_id
"""


class MembershipRepository(TenantRepository):
    table = "memberships"
    columns = ("id", "tenant_id", "user_id", "role", "created_at")

    async def get_by_user(self, user_id: UUID, *, for_write: bool = False) -> Any:
        """The acting tenant's membership of `user_id`, or `RecordNotFound`.

        `for_write` locks the row and marks a miss as a would-be write, so the
        post-response probe check records it as `cross_tenant_write`.
        """
        lock = " for update of m" if for_write else ""
        row = await self.conn.fetchrow(
            f"{_MEMBER_SELECT} where m.tenant_id = $1 and m.user_id = $2{lock}",
            self.tenant_id,
            user_id,
        )
        if row is None:
            raise RecordNotFound(self.table, user_id, self.tenant_id, write=for_write)
        return row

    async def page(
        self, *, limit: int, after: tuple[Any, UUID] | None = None
    ) -> list[Any]:
        """One page of the acting tenant's members, oldest first.

        Keyset paging on a total order (`created_at`, then `user_id`): `after`
        is the last (created_at, user_id) of the previous page, so a page
        neither skips nor repeats a member when others join or leave.
        """
        if after is None:
            return await self.conn.fetch(
                f"{_MEMBER_SELECT} where m.tenant_id = $1"
                " order by m.created_at, m.user_id limit $2",
                self.tenant_id,
                limit,
            )
        return await self.conn.fetch(
            f"{_MEMBER_SELECT} where m.tenant_id = $1"
            " and (m.created_at, m.user_id) > ($3, $4)"
            " order by m.created_at, m.user_id limit $2",
            self.tenant_id,
            limit,
            after[0],
            after[1],
        )


def member_view(row: Any) -> dict[str, Any]:
    """The wire shape of one member: `{user_id, role, full_name, created_at}`."""
    return {
        "user_id": row["user_id"],
        "role": row["role"],
        "full_name": row["full_name"],
        "created_at": row["created_at"],
    }


class MembershipService:
    """Membership changes for one acting tenant, on the caller's connection."""

    def __init__(self, conn: Connection, tenant_id: UUID) -> None:
        self.conn = conn
        self.tenant_id = tenant_id
        self.repo = MembershipRepository(conn, tenant_id)

    def _one(self, status: str, user_id: UUID) -> None:
        """Every membership write must touch exactly one row. RLS refuses a
        write by matching nothing, without an error; auditing that as a change
        would record one that never happened. Zero rows is the same answer as
        a member who is not there -- and the request rolls back, audit row
        included."""
        if not status.endswith(" 1"):
            raise RecordNotFound(self.repo.table, user_id, self.tenant_id, write=True)

    async def _audit(
        self, action: str, entity_id: UUID, metadata: dict[str, Any]
    ) -> None:
        if not is_audit_action(action):  # a programming error, never input
            raise ValueError(f"{action!r} is not in the audit-action registry")
        await self.conn.execute(
            "select audit.write($1, $2, 'membership', $3, $4::jsonb)",
            self.tenant_id,
            action,
            entity_id,
            json.dumps(metadata),
        )

    async def list_members(
        self, *, limit: int, after: tuple[Any, UUID] | None = None
    ) -> list[dict[str, Any]]:
        return [member_view(r) for r in await self.repo.page(limit=limit, after=after)]

    async def change_role(self, user_id: UUID, role: str) -> dict[str, Any]:
        """Re-role a member. A no-op (same role) still passes the guards but is
        not a change, so it writes no audit row."""
        current = await self.repo.get_by_user(user_id, for_write=True)
        self._one(
            await self.conn.execute(
                "update public.memberships set role = $3::app.member_role"
                " where tenant_id = $1 and user_id = $2",
                self.tenant_id,
                user_id,
                role,
            ),
            user_id,
        )
        if current["role"] != role:
            await self._audit(
                "membership.role_changed",
                current["id"],
                {
                    "user_id": str(user_id),
                    "from_role": current["role"],
                    "to_role": role,
                },
            )
        return member_view(await self.repo.get_by_user(user_id))

    async def remove(self, user_id: UUID) -> None:
        """Remove a member. The audit row is written BEFORE the delete: once a
        member removes themselves they are no longer one, and `audit.write`
        requires the caller to belong to the tenant it names. Order inside the
        one transaction changes nothing else -- a refused delete rolls back
        the audit row with it."""
        current = await self.repo.get_by_user(user_id, for_write=True)
        await self._audit(
            "membership.removed",
            current["id"],
            {"user_id": str(user_id), "role": current["role"]},
        )
        self._one(
            await self.conn.execute(
                "delete from public.memberships where tenant_id = $1 and user_id = $2",
                self.tenant_id,
                user_id,
            ),
            user_id,
        )

    async def transfer_ownership(self, from_user_id: UUID, to_user_id: UUID) -> None:
        """Make `to_user_id` an owner, THEN make `from_user_id` an admin.

        Promote first, demote second, in the caller's one transaction, so the
        tenant has an owner at every instant (FR-029): were the demotion
        first, the last-owner guard would refuse it -- correctly -- and a
        tenant with a single owner could never hand over.
        """
        recipient = await self.repo.get_by_user(to_user_id, for_write=True)
        await self.repo.get_by_user(from_user_id, for_write=True)
        self._one(
            await self.conn.execute(
                "update public.memberships set role = 'owner'"
                " where tenant_id = $1 and user_id = $2",
                self.tenant_id,
                to_user_id,
            ),
            to_user_id,
        )
        self._one(
            await self.conn.execute(
                "update public.memberships set role = 'admin'"
                " where tenant_id = $1 and user_id = $2",
                self.tenant_id,
                from_user_id,
            ),
            from_user_id,
        )
        await self._audit(
            "membership.ownership_transferred",
            recipient["id"],
            {"from_user_id": str(from_user_id), "to_user_id": str(to_user_id)},
        )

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

__all__ = ["MemberChanged", "MembershipRepository", "MembershipService"]


class MemberChanged(Exception):
    """The member no longer has the role the caller saw (spec 002, edge cases)."""


#: What a member listing shows. Spec 002 amends 001 §2.4: `GET /members` and
#: `PATCH /members/{user_id}` carry `email` (null only when the account has
#: none). Addresses are joined ONLY through `app.member_emails` (migration
#: 0073) and ONLY for the three reading roles -- see `_EMAIL_READERS`.
#: Decision C1 (T067) adds `assignment_count` to the same answers: current
#: assignments for a Field Supervisor, 0 otherwise -- see `_assignment_counts`.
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


#: The roles that may read member addresses (spec 002, contracts/http-api.md
#: "Members, assignments, audit log"). Enforced at three layers, deliberately:
#: the router's `require_role` gate, this service's join below, and
#: `app.member_emails` itself in the database (0073), which returns no rows
#: to anyone else. This layer is the one that joins: a caller_role outside
#: this set never triggers the `member_emails` query at all.
_EMAIL_READERS = frozenset({"owner", "admin", "analyst"})


def member_view(
    row: Any, email: str | None = None, assignment_count: int = 0
) -> dict[str, Any]:
    """The wire shape of one member.

    `email` is always present (absent would be a different contract state):
    the address when the account has one and the caller may read it, else
    null. `assignment_count` is likewise always present and never null
    (T067 C1): the member's current (not revoked) assignments when their
    role is `field_supervisor`, else 0 -- short-circuited here, so stale
    assignment rows on a non-supervisor never surface as a count. It is a
    read-model figure for the role-change dialog sentence only; the
    database guards still decide on confirm.
    """
    return {
        "user_id": row["user_id"],
        "role": row["role"],
        "full_name": row["full_name"],
        "created_at": row["created_at"],
        "email": email,
        "assignment_count": int(assignment_count)
        if row["role"] == "field_supervisor"
        else 0,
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

    async def _emails(self, caller_role: str | None) -> dict[UUID, str | None]:
        """Addresses for this tenant's members, or {} for a non-reading role.

        Defence in depth in the service layer: `app.member_emails` (0073)
        already returns no rows to anyone but Owner/Admin/Analyst of the
        active tenant, but a non-reading `caller_role` does not reach that
        query at all, so a future handler that forgot its `require_role`
        gate still cannot join an address onto a member view. A member
        whose account has no address simply has no row (or a null one);
        either way the view carries `email: null`, never an absent key.
        """
        if caller_role not in _EMAIL_READERS:
            return {}
        rows = await self.conn.fetch(
            "select user_id, email from app.member_emails($1)", self.tenant_id
        )
        return {r["user_id"]: r["email"] for r in rows}

    async def _assignment_counts(self, rows: list[Any]) -> dict[UUID, int]:
        """Current assignment counts for the Field Supervisors among `rows` (C1).

        Only supervisors are queried at all: a non-supervisor's count is 0 by
        definition, however many stale rows exist. The count itself is scoped
        to this tenant and to rows not yet revoked (withdrawn assignments are
        history, not scope). Under caller RLS the assignments SELECT policy
        already limits this to Owner/Admin/Analyst readers of the tenant --
        the same roles that may list members.
        """
        supervisor_ids = [r["user_id"] for r in rows if r["role"] == "field_supervisor"]
        if not supervisor_ids:
            return {}
        fetched = await self.conn.fetch(
            "select user_id, count(*)::int as n from public.user_assignments"
            " where tenant_id = $1 and user_id = any($2::uuid[])"
            " and revoked_at is null group by user_id",
            self.tenant_id,
            supervisor_ids,
        )
        return {r["user_id"]: r["n"] for r in fetched}

    async def list_members(
        self,
        *,
        limit: int,
        after: tuple[Any, UUID] | None = None,
        caller_role: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = await self.repo.page(limit=limit, after=after)
        emails = await self._emails(caller_role)
        counts = await self._assignment_counts(rows)
        return [
            member_view(r, emails.get(r["user_id"]), counts.get(r["user_id"], 0))
            for r in rows
        ]

    async def _locked(self, user_id: UUID, expected_role: str | None) -> Any:
        """The member, locked for a change. With `expected_role`, only while
        they still have it: of two administrators acting at once, the second
        sees the current state first instead of overwriting the other."""
        current = await self.repo.get_by_user(user_id, for_write=True)
        if expected_role is not None and current["role"] != expected_role:
            raise MemberChanged
        return current

    async def change_role(
        self,
        user_id: UUID,
        role: str,
        caller_role: str | None = None,
        expected_role: str | None = None,
    ) -> dict[str, Any]:
        """Re-role a member. A no-op (same role) still passes the guards but is
        not a change, so it writes no audit row."""
        current = await self._locked(user_id, expected_role)
        # Read before the change: who gives up their own reading role may no
        # longer read addresses after it, and the answer must not say "none".
        emails = await self._emails(caller_role)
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
        # The PATCH answer is a `Member` read (002 http-api.md), so it carries
        # the same `email` field as the list -- joined under the same gate.
        # The request body itself still accepts no address.
        updated = await self.repo.get_by_user(user_id)
        counts = await self._assignment_counts([updated])
        return member_view(updated, emails.get(user_id), counts.get(user_id, 0))

    async def remove(self, user_id: UUID, expected_role: str | None = None) -> None:
        """Remove a member. The audit row is written BEFORE the delete: once a
        member removes themselves they are no longer one, and `audit.write`
        requires the caller to belong to the tenant it names. Order inside the
        one transaction changes nothing else -- a refused delete rolls back
        the audit row with it."""
        current = await self._locked(user_id, expected_role)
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

    async def transfer_notice(self, from_user_id: UUID, to_user_id: UUID) -> Any:
        """What the emails about a transfer that just happened say (FR-049).

        Read in the transfer's own transaction, as the previous owner, who is
        an admin by now and may still read addresses (`app.member_emails`).
        A person without a profile is called by their address.
        """
        return await self.conn.fetchrow(
            """
            with person as (
                select m.user_id, e.email, coalesce(p.locale, t.default_locale) as locale,
                       coalesce(p.full_name, e.email, '') as name
                  from public.memberships m
                  join public.tenants t on t.id = m.tenant_id
                  left join public.profiles p on p.user_id = m.user_id
                  left join app.member_emails($1) e on e.user_id = m.user_id
                 where m.tenant_id = $1 and m.user_id in ($2, $3)
            )
            select t.name as tenant_name, now() as at,
                   n.email as new_email, n.locale as new_locale, n.name as new_name,
                   o.email as previous_email, o.locale as previous_locale,
                   o.name as previous_name,
                   exists (select 1 from public.memberships m
                            where m.tenant_id = $1 and m.role = 'owner'
                              and m.user_id <> $3) as other_owner
              from public.tenants t
              join person o on o.user_id = $2
              join person n on n.user_id = $3
             where t.id = $1
            """,
            self.tenant_id,
            from_user_id,
            to_user_id,
        )

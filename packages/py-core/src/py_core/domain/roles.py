"""The five membership roles and spec 001's minimum-role matrix (T031).

`MemberRole` mirrors the database enum `app.member_role` (migration 0004). A
role is a property of a MEMBERSHIP, not of a person: the same user can be an
Analyst in one tenant and a Viewer in another, so nothing here is keyed on a
user.

`MATRIX` is `contracts/http-api.md` §3 of spec 001, cell for cell. Every
decision names its permitted roles explicitly; **no decision compares roles as
greater or lesser** (FR-025). That is why there is no ordering here, no rank
and no `__lt__`: Postgres orders enum values by declaration, so an ordinal
comparison compiles and silently changes meaning the day a value is inserted.
`apps/api/tests/unit/test_role_comparisons.py` scans the repository for one.

The Platform Super Admin is deliberately absent from `MemberRole`: it is a
platform status (`platform_admins`), never a membership role, and holding it
refuses tenant business data by itself (FR-027). Its column is kept apart in
`PLATFORM_ADMIN_CELLS`.
"""

from __future__ import annotations

from enum import StrEnum
from types import MappingProxyType
from typing import Mapping


class MemberRole(StrEnum):
    """`app.member_role`, in declaration order. The order carries no meaning."""

    OWNER = "owner"
    ADMIN = "admin"
    ANALYST = "analyst"
    FIELD_SUPERVISOR = "field_supervisor"
    VIEWER = "viewer"


#: Operations a cell can grant. `transfer` is ownership transfer (Members, Owner
#: only); `own` means the caller's own rows only (`/me`; a Field Supervisor's
#: own assignments).
Op = str
READ, CREATE, UPDATE, DELETE, TRANSFER, OWN = "R", "C", "U", "D", "transfer", "own"

_R = frozenset({READ})
_RU = frozenset({READ, UPDATE})
_RCUD = frozenset({READ, CREATE, UPDATE, DELETE})
_OWN = frozenset({OWN})
_NONE: frozenset[Op] = frozenset()

def _row(**cells: frozenset[Op]) -> Mapping[MemberRole, frozenset[Op]]:
    row = {role: cells.get(role.value, _NONE) for role in MemberRole}
    return MappingProxyType(row)


#: area → role → permitted operations (contracts/http-api.md §3).
MATRIX: Mapping[str, Mapping[MemberRole, frozenset[Op]]] = MappingProxyType(
    {
        "me": _row(owner=_OWN, admin=_OWN, analyst=_OWN, field_supervisor=_OWN, viewer=_OWN),
        "tenant_settings": _row(owner=_RU, admin=_RU, analyst=_R, viewer=_R),
        # Admin: R C U D, but NOT on owners -- enforced by the membership guard
        # (0008), recorded here so a caller cannot read the cell as unlimited.
        "members": _row(owner=_RCUD | {TRANSFER}, admin=_RCUD, analyst=_R),
        "regions": _row(owner=_RCUD, admin=_RCUD, analyst=_R),
        "assignments": _row(owner=_RCUD, admin=_RCUD, analyst=_R, field_supervisor=_OWN),
        "audit_log": _row(owner=_R, admin=_R),
        "security_events": _row(),
    }
)

#: The Platform Super Admin's column of §3: `/me`, member metadata across
#: tenants, `security_events` read, and the tenant lifecycle -- nothing else.
PLATFORM_ADMIN_CELLS: Mapping[str, frozenset[Op]] = MappingProxyType(
    {
        "me": _OWN,
        "members": frozenset({"metadata"}),
        "security_events": _R,
        "tenant_lifecycle": frozenset({"lifecycle"}),
    }
)

#: Admin acts on members, but never on an owner's membership (§3, FR-028).
ADMIN_MAY_NOT_ACT_ON_OWNERS = True


def roles_allowed(area: str, op: Op) -> frozenset[MemberRole]:
    """The explicit set of roles permitted `op` on `area` -- never a threshold."""
    return frozenset(role for role, ops in MATRIX[area].items() if op in ops)

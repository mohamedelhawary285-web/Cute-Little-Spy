"""The role gate (spec 001 T035).

**Explicit role arrays only.** Never an ordinal comparison. Postgres orders
enum values by declaration order, so `role >= 'analyst'` compiles, reads
sensibly, and changes meaning the day a value is inserted into the middle of
`app.member_role` -- silently widening or narrowing every gate that used it
(FR-025). The array is passed to `app.has_role(tenant, roles[])`, so the
database and the API agree by construction rather than by two parallel lists.

The check runs in the database rather than against `TenantContext.role` even
though that field is right there. Principle VI: no layer may assume another has
already checked, and this is the layer that can be reached by a handler someone
adds tomorrow without the dependency.
"""

from __future__ import annotations

from typing import Annotated, Callable

from fastapi import Depends, Request

from api.deps.active_tenant import TenantContext, active_tenant
from api.problems import problem
from api.security.security_events import note_refusal
from py_core.domain.roles import MemberRole

__all__ = [
    "ANALYSIS_READERS",
    "READERS",
    "ROLES",
    "WRITERS",
    "AnalysisReader",
    "FieldWriter",
    "Member",
    "Writer",
    "require_role",
]

#: The five membership roles, as wire values -- the database enum values
#: verbatim (contract §1 "Enums").
# One list, owned by the domain model; `test_audit_action_registry.py` holds
# it to the database enum `app.member_role`.
ROLES = tuple(role.value for role in MemberRole)


def require_role(*roles: str, refusal: str = "forbidden") -> Callable:
    """Build a dependency admitting exactly `roles` and nothing else.

    `refusal` is the problem a refused member gets: the analysis reads of spec
    015 answer `role_not_permitted`, as `/analysis/*` does."""
    if not roles:
        raise ValueError(
            "require_role needs at least one role: an empty gate admits nobody"
        )
    unknown = set(roles) - set(ROLES)
    if unknown:
        raise ValueError(
            f"unknown role(s) {sorted(unknown)}; expected a subset of {ROLES}"
        )

    async def _gate(
        request: Request,
        tenant: Annotated[TenantContext, Depends(active_tenant)],
    ) -> TenantContext:
        ok = await request.state.db.fetchval(
            "select app.has_role($1, $2::app.member_role[])",
            tenant.tenant_id,
            list(roles),
        )
        if not ok:
            note_refusal(request, "role_refused", target_tenant=tenant.tenant_id)
            raise problem(request, refusal)
        return tenant

    return _gate


# ---------------------------------------------------------------------------
# The gates the market-data routes share (specs 004 and 015)
# ---------------------------------------------------------------------------

#: Who may read market data, and what only editors see or change.
READERS = ("owner", "admin", "analyst", "viewer", "field_supervisor")
WRITERS = ("owner", "admin", "analyst")
#: Records with a place: a Field Supervisor too, in their regions (ADR 0020).
FIELD_WRITERS = (*WRITERS, "field_supervisor")
#: The dashboard, campaigns and company-wide figures: no Field Supervisor
#: (015 D66, D78).
ANALYSIS_READERS = ("owner", "admin", "analyst", "viewer")

Member = Annotated[TenantContext, Depends(require_role(*READERS))]
Writer = Annotated[TenantContext, Depends(require_role(*WRITERS))]
FieldWriter = Annotated[TenantContext, Depends(require_role(*FIELD_WRITERS))]
AnalysisReader = Annotated[
    TenantContext,
    Depends(require_role(*ANALYSIS_READERS, refusal="role_not_permitted")),
]

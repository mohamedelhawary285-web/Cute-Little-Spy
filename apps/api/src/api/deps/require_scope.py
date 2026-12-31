"""Field Supervisor scope, enforced at the API as well as by RLS (T036, FR-037).

The rule is stated here, at the point of use, rather than hidden inside a
helper: **Owner, Admin and Analyst are not scope-limited.** Folding that into a
generic `has_access()` would make the exemption invisible to a reader of the
handler, which is precisely how a scope check comes to be applied to the wrong
role -- or quietly dropped.

Scope is also enforced by RLS. This is the second layer, not the only one
(Principle VI).
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request

from api.deps.active_tenant import TenantContext, active_tenant
from api.problems import problem
from api.security.security_events import note_refusal

__all__ = ["refuse_out_of_scope", "require_scope"]


def refuse_out_of_scope(request: Request, tenant: TenantContext) -> Exception:
    """The one answer, recorded once, for whatever lies outside the caller's
    regions: also when the database is what found it (0074)."""
    note_refusal(request, "out_of_scope", target_tenant=tenant.tenant_id)
    return problem(request, "out_of_scope")


async def require_scope(
    request: Request,
    tenant: Annotated[TenantContext, Depends(active_tenant)],
    region_id: UUID | None = None,
) -> TenantContext:
    """Refuse a scope-limited caller reaching outside their assignments.

    A Field Supervisor with NO assignments reaches nothing -- an empty
    assignment list is not a wildcard. That asymmetry is the one worth being
    explicit about: for every other role an empty list means "not applicable",
    and reading the two the same way would hand an unassigned supervisor the
    whole tenant.
    """
    if not tenant.is_scope_limited:
        return tenant
    if region_id is None:
        # A scope-limited caller on a route that names no region cannot be
        # placed inside or outside scope, so the route itself is not theirs.
        raise refuse_out_of_scope(request, tenant)
    if region_id not in tenant.assignments:
        raise refuse_out_of_scope(request, tenant)
    return tenant

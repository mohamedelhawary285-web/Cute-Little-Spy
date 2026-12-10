"""Tenant settings (spec 001 contract §2.3).

The minimal route that exercises the whole pipeline end to end, so the
authorization chain is provable before any story endpoint exists. Read is
Owner, Admin, Analyst and Viewer per the role matrix of contract §3 -- a Field
Supervisor is absent from that row and is therefore refused.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.require_role import require_role
from api.problems import problem

router = APIRouter(tags=["tenant"])


@router.get("/tenant", summary="Read tenant settings")
@contract("stable")
async def read_tenant(
    request: Request,
    tenant: Annotated[
        TenantContext, Depends(require_role("owner", "admin", "analyst", "viewer"))
    ],
) -> dict[str, Any]:
    row = await request.state.db.fetchrow(
        """
        select id, name, slug, country, default_locale, base_currency, timezone,
               auto_approve_enabled, approved_edit_policy
          from public.tenants where id = $1
        """,
        tenant.tenant_id,
    )
    if row is None:
        # Unreachable through the pipeline -- active_tenant already proved
        # membership -- but a policy change could make it reachable, and
        # `not_found` is the one answer that leaks nothing either way.
        raise problem(request, "not_found")
    return {**dict(row), "role": tenant.role}

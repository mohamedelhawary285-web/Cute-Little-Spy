"""Tenant settings (spec 001 contract §2.3, T047).

Read is Owner, Admin, Analyst and Viewer per the role matrix of contract §3 --
a Field Supervisor is absent from that row and is therefore refused. Update is
Owner and Admin.

`PATCH /tenant` rules, each one load-bearing:

* `status` and `slug` are read-only here BY DESIGN (FR-050): a body naming
  them is `validation_failed` 422 with an `errors` entry, never a silent
  ignore. The auto-approval settings are refused the same way -- they move
  only through spec 005's `app.set_auto_approval`, which audits them as their
  own action.
* Every change writes exactly ONE `tenant.settings_changed` audit row, in the
  same transaction as the change (FR-039), carrying the changed fields only
  as `{"before": {...}, "after": {...}}`. A PATCH that changes nothing writes
  nothing -- an audit row for a non-event would be noise in the one trail that
  must be read.
"""

from __future__ import annotations

import json
from typing import Annotated, Any

import asyncpg
from fastapi import APIRouter, Depends, Request

from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.require_role import require_role
from api.problems import problem
from api.schemas.patch_body import openapi_body, read_patch
from api.schemas.tenant import TENANT_READ_ONLY, TENANT_WRITABLE, TenantPatch

router = APIRouter(tags=["tenant"])

_SELECT = """
    select id, name, slug, country, default_locale, base_currency, timezone,
           auto_approve_enabled, approved_edit_policy::text as approved_edit_policy,
           ai_external_allowed
      from public.tenants where id = $1
"""


async def _settings(request: Request, tenant: TenantContext) -> dict[str, Any]:
    row = await request.state.db.fetchrow(_SELECT, tenant.tenant_id)
    if row is None:
        # Unreachable through the pipeline -- active_tenant already proved
        # membership -- but a policy change could make it reachable, and
        # `not_found` is the one answer that leaks nothing either way.
        raise problem(request, "not_found")
    return {**dict(row), "role": tenant.role}


@router.get("/tenant", summary="Read tenant settings")
@contract("stable")
async def read_tenant(
    request: Request,
    tenant: Annotated[
        TenantContext, Depends(require_role("owner", "admin", "analyst", "viewer"))
    ],
) -> dict[str, Any]:
    return await _settings(request, tenant)


@router.patch(
    "/tenant",
    summary="Update tenant settings",
    openapi_extra=openapi_body(TenantPatch),
)
@contract("stable")
async def update_tenant(
    request: Request,
    tenant: Annotated[TenantContext, Depends(require_role("owner", "admin"))],
) -> dict[str, Any]:
    body = await read_patch(request, TenantPatch, read_only=TENANT_READ_ONLY)
    wanted = {
        k: getattr(body, k) for k in TENANT_WRITABLE if k in body.model_fields_set
    }

    conn = request.state.db
    if "timezone" in wanted:
        # The database refuses an unknown zone with a bespoke SQLSTATE the
        # catalogue does not map; checking first keeps it a field error.
        known = await conn.fetchval(
            "select exists (select 1 from pg_catalog.pg_timezone_names where name = $1)",
            wanted["timezone"],
        )
        if not known:
            raise problem(
                request,
                "validation_failed",
                errors=[{"field": "timezone", "code": "invalid"}],
            )

    # Locked, so `before` is the value this change actually replaced even if
    # another admin is saving at the same moment.
    current = await conn.fetchrow(
        """
        select name, country, default_locale, base_currency, timezone,
               approved_edit_policy::text as approved_edit_policy,
               ai_external_allowed
          from public.tenants where id = $1
           for update
        """,
        tenant.tenant_id,
    )
    if current is None:
        raise problem(request, "not_found")

    changed = {k: v for k, v in wanted.items() if current[k] != v}
    if changed:
        # Column names come from TENANT_WRITABLE only, never from the body.
        assignments = ", ".join(
            f"{col} = ${i}{'::app.approved_edit_policy' if col == 'approved_edit_policy' else ''}"
            for i, col in enumerate(changed, start=2)
        )
        await conn.execute(
            f"update public.tenants set {assignments} where id = $1",
            tenant.tenant_id,
            *changed.values(),
        )
        if "base_currency" in changed:
            # The fx-consistency trigger is deferred to commit, which runs
            # after the response is decided -- too late for a problem body.
            # Firing it now turns a conflicting rate into a field error.
            try:
                await conn.execute(
                    "set constraints public.tg_tenants_base_currency_fx_consistent immediate"
                )
            except asyncpg.CheckViolationError:
                raise problem(
                    request,
                    "validation_failed",
                    errors=[{"field": "base_currency", "code": "invalid"}],
                ) from None
        metadata = {
            "before": {k: current[k] for k in changed},
            "after": changed,
        }
        await conn.execute(
            "select audit.write($1, 'tenant.settings_changed', 'tenant', $1, $2::jsonb)",
            tenant.tenant_id,
            json.dumps(metadata),
        )
    return await _settings(request, tenant)

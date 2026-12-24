"""A company's branches with the distance to our nearest one (spec 015 T111,
US13, contracts/http-api.md §3).

`app.branch_distances` (migration 0064) measures; nothing here recalculates it.

**Who sees what**, as in `products.py`: every member may read. Owners, Admins
and Analysts also see branches and pictures that are not approved yet, without
a distance. The route applies that rule itself, because row level security
hides unapproved rows from a Viewer but not from a Field Supervisor.

An archived company answers an empty list, and an id of another tenant answers
exactly what an unknown one does.
"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.require_role import require_role
from api.schemas.branches import BranchList

router = APIRouter(tags=["market-data"])

_EDITORS = frozenset({"owner", "admin", "analyst"})
Member = Annotated[
    TenantContext,
    Depends(require_role(*sorted(_EDITORS), "viewer", "field_supervisor")),
]

_BRANCHES = """
select l.id, l.name, l.address,
       extensions.st_y(l.geom::extensions.geometry) as lat,
       extensions.st_x(l.geom::extensions.geometry) as lng,
       l.review_state::text as review_state,
       d.nearest_id, d.nearest_name, d.metres,
       s.pictures, s.latest_picture_on
  from public.locations l
  join public.companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
  left join app.branch_distances($1, $2) d on d.location_id = l.id
 cross join lateral (
   select count(*) as pictures, max(i.taken_on) as latest_picture_on
     from public.store_images i
    where i.tenant_id = l.tenant_id and i.location_id = l.id
      and ($3::boolean or i.review_state = 'approved')) s
 where l.tenant_id = $1 and l.company_id = $2 and c.archived_at is null
   and ($3::boolean or l.review_state = 'approved')
 order by l.name, l.id
"""

_OWN = """
select l.id, l.name,
       extensions.st_y(l.geom::extensions.geometry) as lat,
       extensions.st_x(l.geom::extensions.geometry) as lng
  from public.v_approved_locations l
  join public.v_approved_companies c
    on c.tenant_id = l.tenant_id and c.id = l.company_id
 where l.tenant_id = $1 and c.kind = 'own' and c.id <> $2 and l.geom is not null
 order by l.name, l.id
"""


@router.get(
    "/branches",
    summary="List a company's branches with the distance to our nearest one",
    response_model=BranchList,
)
@contract("stable")
async def list_branches(
    request: Request, tenant: Member, company_id: Annotated[UUID, Query()]
) -> dict[str, Any]:
    """Every branch by name, on the map or not. `own` holds our approved
    branches that are on the map; `unplaced` counts the items that are not."""
    conn = request.state.db
    rows = await conn.fetch(
        _BRANCHES, tenant.tenant_id, company_id, tenant.role in _EDITORS
    )
    own = await conn.fetch(_OWN, tenant.tenant_id, company_id)
    same = ("id", "name", "address", "lat", "lng", "review_state")
    return {
        "items": [
            {
                **{k: r[k] for k in same},
                "nearest": (
                    None
                    if r["nearest_id"] is None
                    else {
                        "branch_id": r["nearest_id"],
                        "name": r["nearest_name"],
                        "metres": round(r["metres"], 1),
                    }
                ),
                "pictures": r["pictures"],
                "latest_picture_on": r["latest_picture_on"],
            }
            for r in rows
        ],
        "own": [dict(r) for r in own],
        "unplaced": sum(r["lat"] is None for r in rows),
    }

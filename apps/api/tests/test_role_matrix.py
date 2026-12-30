"""Every cell of the minimum-role matrix, through the real app (spec 001 T062;
FR-025, FR-026, SC-006).

Driven from `py_core.domain.roles`: the role list is `MemberRole`, and each
spec-001 operation's permitted set is `roles_allowed(area, op)` over `MATRIX`.
`SECTION_3` below is `contracts/http-api.md` §3 transcribed by hand, and
`test_roles_module_is_section_3` holds `MATRIX` to it, so neither can drift
from the contract without a failure here.

`CELLS` maps every operation of the route table to the matrix row that decides
it. `test_every_cell_is_decided` asserts that the route table x `MemberRole`
is exactly the set of parametrised cases: a new route, or a new role, with no
decision fails before anything is sent. The only operations not probed are
named in `UNGATED` (no authentication or no tenant, so no role decides them).

Operations from later specs on the same table are probed against THEIR
contract, recorded in `OTHER_SPECS` with its source: market-data reads are any
member and writes Owner/Admin/Analyst, plus the Field Supervisor for records
with a place (ADR 0020) (spec 004 http-api; generated from
`integration/_market_data_fixtures.py`, so until those routes merge their
cells are "not in the route table" and `test_every_cell_is_decided` fails), and `/analysis/*` is Owner, Admin, Analyst and
Viewer with the route's own refusal slug `role_not_permitted` (spec 010 §6).
The invitations (§2.8) are the Owner's and the Admin's.

Allowed -> any of 2xx, 404, 409 or 422 (never 401/403); refused -> 403
with the row's slug. Every write probe is harmless by construction: unknown
ids, a parent that does not exist, a `location` scope refused before the
database, or an unchanged value. Runs in a tenant of its own, with one member
per role, deleted afterwards.
"""

from __future__ import annotations

import asyncio
import os
import random
import sys
import uuid
from pathlib import Path
from typing import Any, Callable

import asyncpg
import pytest

from api.contract import iter_api_routes
from api.main import create_app
from py_core.domain.roles import MATRIX, OWN, MemberRole, roles_allowed

# The spec-004 contract tables live beside the market-data integration tests.
sys.path.insert(0, str(Path(__file__).with_name("integration")))
import _market_data_fixtures as md  # noqa: E402

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)

ROLES = tuple(MemberRole)

#: contracts/http-api.md §3, membership columns, cell for cell.
SECTION_3: dict[str, dict[str, set[str]]] = {
    "me": {
        r: {"own"} for r in ("owner", "admin", "analyst", "field_supervisor", "viewer")
    },
    "tenant_settings": {
        "owner": {"R", "U"},
        "admin": {"R", "U"},
        "analyst": {"R"},
        "field_supervisor": set(),
        "viewer": {"R"},
    },
    "members": {
        "owner": {"R", "C", "U", "D", "transfer"},
        "admin": {"R", "C", "U", "D"},
        "analyst": {"R"},
        "field_supervisor": set(),
        "viewer": set(),
    },
    "regions": {
        "owner": {"R", "C", "U", "D"},
        "admin": {"R", "C", "U", "D"},
        "analyst": {"R"},
        "field_supervisor": set(),
        "viewer": set(),
    },
    "assignments": {
        "owner": {"R", "C", "U", "D"},
        "admin": {"R", "C", "U", "D"},
        "analyst": {"R"},
        "field_supervisor": {"own"},
        "viewer": set(),
    },
    "audit_log": {
        "owner": {"R"},
        "admin": {"R"},
        "analyst": set(),
        "field_supervisor": set(),
        "viewer": set(),
    },
    "security_events": {
        r: set() for r in ("owner", "admin", "analyst", "field_supervisor", "viewer")
    },
}

#: Rows the route table needs that §3 does not carry, with their source.
OTHER_SPECS: dict[str, frozenset[str]] = {
    # spec 001 §2.8: "Min role Admin" -- the explicit set, never a threshold.
    "invitations": frozenset({"owner", "admin"}),
    # spec 004 http-api: dimension reads by every role.
    "market_data": frozenset(
        {"owner", "admin", "analyst", "field_supervisor", "viewer"}
    ),
    # spec 004 http-api:8, FR-008: "write = Owner/Admin/Analyst".
    "market_data_write": frozenset(md.WRITERS),
    # ADR 0020 (D79): a Field Supervisor sends in and corrects records with a
    # place, never deletes them. Which places is `test_supervisor_scope.py`'s.
    "field_write": frozenset({*md.WRITERS, "field_supervisor"}),
    # spec 010 §6: Viewer and above, Field Supervisor excluded.
    "analysis": frozenset({"owner", "admin", "analyst", "viewer"}),
    # spec 005 http-api: the queue and bulk approval are the reviewers'
    # (Viewer and Field Supervisor refused). The transition route admits
    # EVERY member role -- the matrix's resubmission arm names the ORIGINAL
    # SUBMITTER with no role qualifier, so a demoted submitter keeps that
    # one arm -- and the DATABASE decides per arm: every legal arm a Viewer
    # asks is refused there (403), and the only arm they can pass is the
    # contract's own. The matrix test's probe (an unknown id) answers 404
    # for every admitted role alike.
    "review_queue": frozenset({"owner", "admin", "analyst"}),
    "review_transition": frozenset(
        {"owner", "admin", "analyst", "field_supervisor", "viewer"}
    ),
}

UNGATED = {
    "GET /healthz",  # no authentication
    "GET /readyz",  # no authentication
    "POST /auth/sign-in",  # no authentication (RD-01)
    "POST /auth/confirm",
    "POST /auth/magic-link",
    "POST /auth/password-reset",
    "POST /invitations/accept",  # §2.8 min role "-": no tenant, no role
}

Req = Callable[[dict[str, str]], tuple[str, str, dict[str, Any] | None]]
_Q = "granularity=month&period_start=2026-12-01"

#: operation -> (area, matrix op, refusal slug, harmless request)
CELLS: dict[str, tuple[str, str, str, Req]] = {
    "GET /me": ("me", OWN, "forbidden", lambda w: ("GET", "/me", None)),
    "PATCH /me": ("me", OWN, "forbidden", lambda w: ("PATCH", "/me", {})),
    "GET /tenant": (
        "tenant_settings",
        "R",
        "forbidden",
        lambda w: ("GET", "/tenant", None),
    ),
    "PATCH /tenant": (
        "tenant_settings",
        "U",
        "forbidden",
        lambda w: ("PATCH", "/tenant", {"default_locale": "en"}),
    ),
    "GET /members": ("members", "R", "forbidden", lambda w: ("GET", "/members", None)),
    "PATCH /members/{user_id}": (
        "members",
        "U",
        "forbidden",
        lambda w: ("PATCH", f"/members/{w['unknown']}", {"role": "analyst"}),
    ),
    "DELETE /members/{user_id}": (
        "members",
        "D",
        "forbidden",
        lambda w: ("DELETE", f"/members/{w['unknown']}", None),
    ),
    "POST /members/transfer-ownership": (
        "members",
        "transfer",
        "forbidden",
        lambda w: ("POST", "/members/transfer-ownership", {"to_user_id": w["unknown"]}),
    ),
    "GET /regions": ("regions", "R", "forbidden", lambda w: ("GET", "/regions", None)),
    "POST /regions": (
        "regions",
        "C",
        "forbidden",
        lambda w: (
            "POST",
            "/regions",
            {
                "name_en": "Matrix",
                "name_ar": "Matrix",
                "country": "SA",
                "parent_region_id": w["unknown"],
            },
        ),
    ),
    "PATCH /regions/{id}": (
        "regions",
        "U",
        "forbidden",
        lambda w: ("PATCH", f"/regions/{w['unknown']}", {"name_en": "Matrix"}),
    ),
    "DELETE /regions/{id}": (
        "regions",
        "D",
        "forbidden",
        lambda w: ("DELETE", f"/regions/{w['unknown']}", None),
    ),
    "GET /assignments": (
        "assignments",
        "R",
        "forbidden",
        lambda w: ("GET", "/assignments?limit=200", None),
    ),
    "POST /assignments": (
        "assignments",
        "C",
        "forbidden",
        lambda w: (
            "POST",
            "/assignments",
            {
                "user_id": w["supervisor"],
                "scope_type": "location",
                "location_id": w["unknown"],
            },
        ),
    ),
    "DELETE /assignments/{id}": (
        "assignments",
        "D",
        "forbidden",
        lambda w: ("DELETE", f"/assignments/{w['unknown']}", None),
    ),
    "GET /audit-log": (
        "audit_log",
        "R",
        "forbidden",
        lambda w: ("GET", "/audit-log", None),
    ),
    "GET /invitations": (
        "invitations",
        "R",
        "forbidden",
        lambda w: ("GET", "/invitations", None),
    ),
    "POST /invitations": (
        "invitations",
        "C",
        "forbidden",
        lambda w: (
            "POST",
            "/invitations",
            {
                "email": "m@matrix.example",
                "role": "field_supervisor",
                "pending_assignments": [
                    {"scope_type": "location", "location_id": w["unknown"]}
                ],
            },
        ),
    ),
    "POST /invitations/{id}/resend": (
        "invitations",
        "U",
        "forbidden",
        lambda w: ("POST", f"/invitations/{w['unknown']}/resend", None),
    ),
    "DELETE /invitations/{id}": (
        "invitations",
        "D",
        "forbidden",
        lambda w: ("DELETE", f"/invitations/{w['unknown']}", None),
    ),
    "GET /analysis/comparison": (
        "analysis",
        "R",
        "role_not_permitted",
        lambda w: (
            "GET",
            f"/analysis/comparison?{_Q}&competitor_ids={w['unknown']}",
            None,
        ),
    ),
    "GET /analysis/dashboard/executive": (
        "analysis",
        "R",
        "role_not_permitted",
        lambda w: (
            "GET",
            f"/analysis/dashboard/executive?{_Q}&competitor_ids={w['unknown']}",
            None,
        ),
    ),
    # Spec 005: the review lifecycle. The transition probe is harmless by
    # construction (an unknown id: the allowed roles get the 404, the
    # refused ones the 403), the queue is readable by the reviewers, and
    # the bulk action's floor matches no row in this world's tenant.
    "GET /reviews/queue": (
        "review_queue",
        "R",
        "forbidden",
        lambda w: ("GET", "/reviews/queue", None),
    ),
    "POST /reviews/bulk-approve": (
        "review_queue",
        "C",
        "forbidden",
        lambda w: (
            "POST",
            "/reviews/bulk-approve",
            {"dimension": "prices", "confidence_min": "0.90"},
        ),
    ),
    "POST /reviews/{dimension}/{id}/transition": (
        "review_transition",
        "U",
        "forbidden",
        lambda w: (
            "POST",
            f"/reviews/prices/{w['unknown']}/transition",
            {"to_state": "under_review"},
        ),
    ),
    # spec 015: the category read surface -- market-data read roles (all five).
    "GET /product-categories": (
        "market_data",
        "R",
        "forbidden",
        lambda w: ("GET", "/product-categories", None),
    ),
    # spec 015 US12: products with their prices -- every member too.
    "GET /product-prices": (
        "market_data",
        "R",
        "forbidden",
        lambda w: ("GET", f"/product-prices?company_id={w['unknown']}", None),
    ),
    "GET /products/{id}/price-history": (
        "market_data",
        "R",
        "forbidden",
        lambda w: ("GET", f"/products/{w['unknown']}/price-history", None),
    ),
    # spec 015 US13: branches for every member; pictures added by editors.
    "GET /branches": (
        "market_data",
        "R",
        "forbidden",
        lambda w: ("GET", f"/branches?company_id={w['unknown']}", None),
    ),
    # spec 015 US14: the dashboard -- analysis readers, so no Field Supervisor.
    "GET /market-summary": (
        "analysis",
        "R",
        "role_not_permitted",
        lambda w: ("GET", "/market-summary?month=2026-12-01", None),
    ),
    "GET /price-changes": (
        "analysis",
        "R",
        "role_not_permitted",
        lambda w: ("GET", "/price-changes?month=2026-12-01", None),
    ),
    "POST /store-images/upload": (
        "field_write",
        "C",
        "forbidden",
        lambda w: ("POST", "/store-images/upload", None),
    ),
}
# Spec 004: every market-data operation (`md.operations()`), the four spec-010
# reads (`GET /prices`, `/prices/{price_id}`, `/locations`,
# `/locations/{location_id}`) included, refused with require_role's `forbidden`;
# the campaign and promotion reads (spec 015 §4) with `role_not_permitted`.
for _op, (_area, _mop, _req) in md.matrix_requests().items():
    CELLS[_op] = (
        _area,
        _mop,
        "role_not_permitted" if _area == "analysis" else "forbidden",
        lambda w, r=_req: (r[0], r[1].format(**w), r[2]),
    )


def _route_table() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for route in iter_api_routes(create_app()):
        for method in route.methods or ():
            if method not in ("HEAD", "OPTIONS"):
                out[f"{method} {route.path}"] = route
    return out


ROUTES = _route_table()
GATED = sorted(op for op in ROUTES if op not in UNGATED)


def allowed(op: str) -> frozenset[str]:
    """The permitted roles for one operation, from `roles.py` where §3 has the row."""
    area, matrix_op = CELLS[op][0], CELLS[op][1]
    if area in OTHER_SPECS:
        return OTHER_SPECS[area]
    granted = roles_allowed(area, matrix_op)
    if area == "assignments" and matrix_op == "R":
        granted |= roles_allowed(area, OWN)  # a Field Supervisor's own rows
    return frozenset(r.value for r in granted)


# ---------------------------------------------------------------------------
# The table itself
# ---------------------------------------------------------------------------


def test_roles_module_is_section_3() -> None:
    as_sets = {
        area: {role.value: set(ops) for role, ops in row.items()}
        for area, row in MATRIX.items()
    }
    assert as_sets == SECTION_3


def test_every_cell_is_decided() -> None:
    missing = sorted(set(GATED) - set(CELLS))
    stale = sorted(set(CELLS) - set(GATED))
    assert not missing, f"operations with no matrix row: {missing}"
    assert not stale, f"CELLS names operations not in the route table: {stale}"
    assert not (UNGATED - set(ROUTES)), f"stale UNGATED: {UNGATED - set(ROUTES)}"
    assert {r.value for r in ROLES} == set(SECTION_3["me"]), "role list drifted"
    cases = {(op, role.value) for op in GATED for role in ROLES}
    assert cases == {(op, role) for op, role in _CASES}
    # Every area of §3 that has a tenant-facing operation is exercised; the
    # one that has none (`security_events`, FR-048) is reached by no route.
    areas = {CELLS[op][0] for op in GATED}
    assert set(SECTION_3) - areas == {"security_events"}
    for op in GATED:
        area, matrix_op = CELLS[op][0], CELLS[op][1]
        if area not in OTHER_SPECS:
            assert any(
                matrix_op in ops for ops in SECTION_3[area].values()
            ), f"{op}: {area}/{matrix_op} is granted to nobody in §3"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def world():
    tag = uuid.uuid4().hex[:10]
    users: list[uuid.UUID] = []

    async def build() -> dict[str, Any]:
        op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
        try:
            tid = await op.fetchval(
                "insert into public.tenants (name, slug, country, base_currency,"
                " default_locale, status) values ($1, $1, 'SA', 'SAR', 'en', 'active')"
                " returning id",
                f"matrix-{tag}",
            )
            people = {}
            for role in ROLES:
                uid = uuid.uuid4()
                email = f"{role.value.replace('_', '')}-{tag}@matrix.example"
                await op.execute(
                    "insert into auth.users (id, instance_id, aud, role, email,"
                    " encrypted_password, email_confirmed_at, created_at, updated_at,"
                    " raw_app_meta_data, raw_user_meta_data) values ($1,"
                    " '00000000-0000-0000-0000-000000000000', 'authenticated',"
                    " 'authenticated', $2, '', now(), now(), now(), '{}', '{}')",
                    uid,
                    email,
                )
                users.append(uid)
                await op.execute(
                    "insert into public.memberships (tenant_id, user_id, role, created_by)"
                    " values ($1, $2, $3::app.member_role, $2)",
                    tid,
                    uid,
                    role.value,
                )
                people[role.value] = {"id": uid, "email": email}
            region = await op.fetchval(
                "insert into public.regions (tenant_id, name_en, name_ar, country)"
                " values ($1, 'Matrix', 'Matrix', 'SA') returning id",
                tid,
            )
            await op.execute(
                "insert into public.user_assignments (tenant_id, user_id, scope_type,"
                " region_id) values ($1, $2, 'region', $3)",
                tid,
                people["field_supervisor"]["id"],
                region,
            )
            return {"tenant": tid, "people": people}
        finally:
            await op.close()

    async def teardown(tid: uuid.UUID) -> None:
        op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
        try:
            await op.execute("delete from public.tenants where id = $1", tid)
            await op.execute(
                """
                delete from auth.users u where u.id = any($1::uuid[])
                   and not exists (select 1 from public.security_events s where s.actor_id = u.id)
                   and not exists (select 1 from public.audit_log l where l.actor_id = u.id)
                """,
                users,
            )
        finally:
            await op.close()

    data = asyncio.run(build())
    try:
        yield data
    finally:
        asyncio.run(teardown(data["tenant"]))


@pytest.fixture
async def api(jwks):
    from httpx import ASGITransport, AsyncClient

    from api.deps.current_user import set_jwks
    from api.security import security_events

    set_jwks(jwks)
    host = f"198.51.100.{random.randint(1, 254)}"
    async with AsyncClient(
        transport=ASGITransport(app=create_app(), client=(host, 4000)),
        base_url="http://testserver",
    ) as ac:
        yield ac
    await security_events.drain()


# ---------------------------------------------------------------------------
# Every cell
# ---------------------------------------------------------------------------

_CASES = [(op, role.value) for op in GATED for role in ROLES]
_ALLOWED_STATUSES = {200, 201, 204, 404, 409, 422}


@pytest.mark.parametrize(("op", "role"), _CASES)
async def test_cell(op: str, role: str, api, world, token_factory) -> None:
    if op not in CELLS:
        pytest.fail(f"{op} has no matrix row: the cell for {role} is undecided")
    _, _, slug, build = CELLS[op]
    person = world["people"][role]
    method, url, body = build(
        {
            "unknown": str(uuid.uuid4()),
            "supervisor": str(world["people"]["field_supervisor"]["id"]),
        }
    )
    assert method == op.split(" ", 1)[0]
    assert ROUTES[op].path_regex.match(url.split("?", 1)[0]), url
    token = token_factory(user_id=person["id"], email=person["email"])
    r = await api.request(
        method,
        url,
        json=body,
        headers={
            "Authorization": f"Bearer {token}",
            "X-Tenant-Id": str(world["tenant"]),
        },
    )
    if role in allowed(op):
        assert (
            r.status_code in _ALLOWED_STATUSES
        ), f"{op} is allowed for {role} but answered {r.status_code}: {r.text}"
        if op == "GET /assignments" and role == "field_supervisor":
            items = r.json()["items"]
            assert items and {i["user_id"] for i in items} == {
                str(person["id"])
            }, "a Field Supervisor must read their own rows only"
    else:
        assert (
            r.status_code == 403
        ), f"{op} is refused for {role} but answered {r.status_code}: {r.text}"
        assert r.json()["type"] == f"/problems/{slug}", r.text


@pytest.mark.parametrize("role", [r.value for r in ROLES])
async def test_the_audit_file_has_the_roles_of_the_list(
    role: str, api, world, token_factory
) -> None:
    """The download of spec 002 US8 is the same route with another format."""
    person = world["people"][role]
    token = token_factory(user_id=person["id"], email=person["email"])
    r = await api.get(
        "/audit-log?format=csv",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Tenant-Id": str(world["tenant"]),
        },
    )
    if role in allowed("GET /audit-log"):
        assert r.status_code == 200, r.text
        assert r.headers["content-type"].startswith("text/csv")
    else:
        assert r.status_code == 403, r.text
        assert r.json()["type"] == "/problems/forbidden"

"""Cross-tenant sweep over the whole route table (spec 001 T043, T074; FR-002,
FR-003, FR-013, SC-001).

**Covered: 98 operations** -- the figure SC-001 is claimed against, asserted by
`test_operation_count` and printed with `-s` (arithmetic at `EXPECTED_OPERATIONS`). It is every operation of
`iter_api_routes(create_app())` except:

- `GET /healthz`, `GET /readyz` -- no authentication, no tenant;
- `POST /auth/*` (four) -- no authentication, no tenant (RD-01);
- a route declared `contract(..., implemented=False)`: it answers 501, so there
  is no behaviour to sweep yet.

The sweep is GENERATED from the route table, and `PROBES` says how to aim each
operation at tenant B. A route with no entry fails `test_every_route_is_swept`
and its own parametrised case, so a new route cannot slip through unswept; an
entry for a route that no longer exists fails the same test.

For each operation, acting as tenant A's Owner (every role grant, so any refusal
is tenancy, never the role gate):

- **identifier probes**: the request is sent once with tenant-B identifiers (a
  real B row of that resource) and once with fresh unknown uuids, under the same
  `X-Request-Id` so `instance` matches. Status, content type and body bytes must
  be IDENTICAL; for a path identifier the status must be 403 or 404. Query and
  body identifiers (filters, `parent_region_id`, `to_user_id`, ...) are probed
  the same way -- http-api §1: "a wrong guess is indistinguishable from a record
  the caller may not reach".
- **plain requests** (lists, `PATCH /tenant`, `/me`): no tenant-B id appears in
  the response, and tenant A's own row does.

`test_acting_tenant_switch` drives the seeded `dual@acme.example` (Analyst in
`acme`, Viewer in `globex`) through every list it can read in both tenants: each
list changes completely, and no row of the other tenant survives the switch.

Tenants A and B are built per module under unique names and deleted afterwards;
users the security-event writer recorded (ON DELETE RESTRICT) are left in place.
"""

from __future__ import annotations

import asyncio
import io
import os
import random
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import asyncpg
import pytest
from PIL import Image

from api.contract import is_implemented, iter_api_routes
from api.main import create_app

# The spec-004 contract tables live beside the market-data integration tests.
sys.path.insert(0, str(Path(__file__).with_name("integration")))
import _market_data_fixtures as md  # noqa: E402

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)

#: The SC-001 figure. Change it only together with the module docstring.
#: 22 (spec 001 + 010) + 56 (spec 004): twelve resources x five operations
#: (`md.operations()`) = 60, less the four that already existed and are still
#: counted in the 22 (`GET /prices`, `GET /prices/{price_id}`, `GET
#: /locations`, `GET /locations/{location_id}`). Until the spec-004 routes
#: merge, `create_app()` has only 22 and this test fails by design.
#: + 3 (spec 005): `GET /reviews`, `POST /reviews/bulk-approve` and
#: `POST /reviews/{dimension}/{id}/transition`.
#: + 2 (spec 015 US12): the product price list and one product's history.
#: + 2 (spec 015 US13): a company's branches and the picture upload.
#: + 10 (spec 015 US2): campaigns and promotions, five operations each.
#: + 2 (spec 015 US14): the dashboard and the price changes of a month.
#: + 4 (spec 002): list, send, send again and revoke an invitation.
#: + 1 (spec 002): accept one.
EXPECTED_OPERATIONS = 98

Req = tuple[str, str, dict[str, Any] | None]
Build = Callable[[dict[str, str]], Req]


def _skipped(path: str, route: Any) -> bool:
    return (
        path in ("/healthz", "/readyz")
        or path.startswith("/auth/")
        or not is_implemented(route)
    )


def _route_table() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for route in iter_api_routes(create_app()):
        for method in route.methods or ():
            if method not in ("HEAD", "OPTIONS"):
                out[f"{method} {route.path}"] = route
    return out


ROUTES = _route_table()
SWEPT = sorted(op for op, route in ROUTES.items() if not _skipped(route.path, route))


@dataclass(frozen=True)
class Probe:
    """How to aim one operation at tenant B. `ids` builders receive either
    tenant B's identifiers or unknown ones; `plain` receives tenant A's."""

    plain: Build | None = None
    expect_own: str | None = None
    ids: tuple[Build, ...] = field(default_factory=tuple)
    headers: dict[str, str] = field(default_factory=dict)


def _r(method: str, url: str, body: dict[str, Any] | None = None) -> Build:
    """A request template; `{name}` in the url or a body string takes an id."""
    return lambda i: (
        method,
        url.format(**i),
        None
        if body is None
        else {k: v.format(**i) if isinstance(v, str) else v for k, v in body.items()},
    )


_AQ = "granularity=month&period_start=2026-12-01"
#: A real picture, so the upload reaches the row it must refuse.
_png = io.BytesIO()
Image.new("RGB", (1, 1)).save(_png, "PNG")
_PICTURE = _png.getvalue()
_REGION = {"name_en": "Swept", "name_ar": "Swept", "country": "SA"}

PROBES: dict[str, Probe] = {
    # /me needs no X-Tenant-Id; it is sent anyway and ignored.
    "GET /me": Probe(plain=_r("GET", "/me"), expect_own="tenant"),
    "PATCH /me": Probe(ids=(_r("PATCH", "/me", {"last_tenant_id": "{tenant}"}),)),
    "GET /tenant": Probe(plain=_r("GET", "/tenant"), expect_own="tenant"),
    "PATCH /tenant": Probe(
        plain=_r("PATCH", "/tenant", {"default_locale": "en"}), expect_own="tenant"
    ),
    "GET /members": Probe(plain=_r("GET", "/members?limit=200"), expect_own="member"),
    "PATCH /members/{user_id}": Probe(
        ids=(_r("PATCH", "/members/{member}", {"role": "viewer"}),)
    ),
    "DELETE /members/{user_id}": Probe(ids=(_r("DELETE", "/members/{member}"),)),
    "POST /members/transfer-ownership": Probe(
        ids=(_r("POST", "/members/transfer-ownership", {"to_user_id": "{member}"}),)
    ),
    "GET /regions": Probe(
        plain=_r("GET", "/regions?limit=200"),
        expect_own="region",
        ids=(_r("GET", "/regions?parent_region_id={region}"),),
    ),
    "POST /regions": Probe(
        ids=(_r("POST", "/regions", {**_REGION, "parent_region_id": "{region}"}),)
    ),
    "PATCH /regions/{id}": Probe(
        ids=(_r("PATCH", "/regions/{region}", {"name_en": "Swept"}),)
    ),
    "DELETE /regions/{id}": Probe(ids=(_r("DELETE", "/regions/{region}"),)),
    "GET /assignments": Probe(
        plain=_r("GET", "/assignments?limit=200"),
        expect_own="assignment",
        ids=(_r("GET", "/assignments?user_id={supervisor}"),),
    ),
    "POST /assignments": Probe(
        ids=(
            _r(
                "POST",
                "/assignments",
                {
                    "user_id": "{supervisor}",
                    "scope_type": "region",
                    "region_id": "{region}",
                },
            ),
        )
    ),
    "DELETE /assignments/{id}": Probe(ids=(_r("DELETE", "/assignments/{assignment}"),)),
    "GET /invitations": Probe(
        plain=_r("GET", "/invitations?limit=200"), expect_own="invitation"
    ),
    # Written out: `_r` fills in the top level of a body only.
    "POST /invitations": Probe(
        ids=(
            lambda i: (
                "POST",
                "/invitations",
                {
                    "email": "swept@sweep.example",
                    "role": "field_supervisor",
                    "pending_assignments": [
                        {"scope_type": "region", "region_id": i["region"]}
                    ],
                },
            ),
        )
    ),
    # The secret is the identifier: somebody else's answers like a made-up one.
    "POST /invitations/accept": Probe(
        ids=(_r("POST", "/invitations/accept", {"token": "{invitation_token}"}),)
    ),
    "POST /invitations/{id}/resend": Probe(
        ids=(_r("POST", "/invitations/{invitation}/resend"),)
    ),
    "DELETE /invitations/{id}": Probe(ids=(_r("DELETE", "/invitations/{invitation}"),)),
    "GET /audit-log": Probe(
        plain=_r("GET", "/audit-log?limit=200"),
        ids=(_r("GET", "/audit-log?entity_id={region}"),),
    ),
    # Market data (spec 004) and analysis (spec 010) share the route table.
    "GET /prices": Probe(
        plain=_r("GET", "/prices"),
        expect_own="price",
        ids=(_r("GET", "/prices?company_id={company}"),),
    ),
    "GET /prices/{price_id}": Probe(ids=(_r("GET", "/prices/{price}"),)),
    "GET /locations": Probe(
        plain=_r("GET", "/locations"),
        expect_own="location",
        ids=(
            _r("GET", "/locations?company_id={company}"),
            _r("GET", "/locations?region_id={region}"),
        ),
    ),
    "GET /locations/{location_id}": Probe(ids=(_r("GET", "/locations/{location}"),)),
    # spec 015: a read of the tenant's in-use product categories.
    "GET /product-categories": Probe(plain=_r("GET", "/product-categories")),
    "GET /product-prices": Probe(
        ids=(_r("GET", "/product-prices?company_id={company}"),)
    ),
    "GET /products/{id}/price-history": Probe(
        ids=(_r("GET", "/products/{product}/price-history"),)
    ),
    "GET /branches": Probe(ids=(_r("GET", "/branches?company_id={company}"),)),
    # Neither takes an id: each answers tenant A's own records only.
    "GET /market-summary": Probe(plain=_r("GET", "/market-summary?month=2026-12-01")),
    "GET /price-changes": Probe(plain=_r("GET", "/price-changes?month=2026-12-01")),
    "POST /store-images/upload": Probe(
        ids=tuple(
            _r(
                "POST",
                "/store-images/upload",
                {"file": _PICTURE, "alt_text": "x", key: hole},
            )
            for key, hole in (
                ("location_id", "{location}"),
                ("product_id", "{product}"),
            )
        )
    ),
    # Region is probed on the dashboard: /analysis/comparison refuses an
    # empty competitor set (422) before it ever looks at the region, so a
    # region probe there would test the competitor gate instead.
    "GET /analysis/comparison": Probe(
        ids=(_r("GET", f"/analysis/comparison?{_AQ}&competitor_ids={{company}}"),)
    ),
    "GET /analysis/dashboard/executive": Probe(
        ids=(
            _r(
                "GET", f"/analysis/dashboard/executive?{_AQ}&competitor_ids={{company}}"
            ),
            _r("GET", f"/analysis/dashboard/executive?{_AQ}&region_id={{region}}"),
        )
    ),
    # Spec 005: the review lifecycle. The queue and the bulk action carry
    # no identifier (the queue answers A's own pending rows -- none, in the
    # sweep's stock -- and the bulk body names a dimension, not a row);
    # the transition route is aimed at a tenant-B record like every other
    # item operation (B's stock price is approved, so the pair asked for
    # is refused as P0002 -- indistinguishable from an unknown id).
    "GET /reviews/queue": Probe(plain=_r("GET", "/reviews/queue?limit=200")),
    "POST /reviews/bulk-approve": Probe(
        plain=_r(
            "POST",
            "/reviews/bulk-approve",
            {"dimension": "prices", "confidence_min": "0.90"},
        )
    ),
    "POST /reviews/{dimension}/{id}/transition": Probe(
        ids=(
            _r(
                "POST",
                "/reviews/prices/{price}/transition",
                {"to_state": "under_review"},
            ),
        )
    ),
}
# Spec 004 market data: every operation from the contract tables. The four
# spec-010 entries above are kept as written (setdefault).
for _op, (_plain, _own, _ids, _hdr) in md.sweep_requests().items():
    PROBES.setdefault(
        _op,
        Probe(
            plain=_r(*_plain) if _plain else None,
            expect_own=_own,
            ids=tuple(_r(*x) for x in _ids),
            headers=_hdr,
        ),
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


async def _stock(op: asyncpg.Connection, label: str, tag: str, users: list) -> dict:
    """One tenant holding a row of every resource the surface exposes."""
    ids = dict(await op.fetchrow(md.STOCK_SQL, f"sweep-{label}-{tag}", "own"))
    people = {}
    for role in ("owner", "analyst", "field_supervisor"):
        uid, email = uuid.uuid4(), f"{label}-{role[:5]}-{tag}@sweep.example"
        users.append(uid)
        await op.execute(
            "insert into auth.users (id, instance_id, aud, role, email,"
            " encrypted_password, email_confirmed_at, created_at, updated_at,"
            " raw_app_meta_data, raw_user_meta_data) values ($1,"
            " '00000000-0000-0000-0000-000000000000', 'authenticated',"
            " 'authenticated', $2, '', now(), now(), now(), '{}', '{}')",
            uid,
            email,
        )
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            ids["tenant"],
            uid,
            role,
        )
        people[role] = {"id": uid, "email": email}
    ids["member"] = people["analyst"]["id"]
    ids["supervisor"] = people["field_supervisor"]["id"]
    ids["assignment"] = await op.fetchval(
        "insert into public.user_assignments (tenant_id, user_id, scope_type,"
        " region_id) values ($1, $2, 'region', $3) returning id",
        ids["tenant"],
        ids["supervisor"],
        ids["region"],
    )
    # Pending, so tenant B's could be sent again or revoked if it were reached.
    ids["invitation_token"] = f"{label}-invited-{tag}@sweep.example"
    ids["invitation"] = await op.fetchval(
        "insert into public.invitations (tenant_id, email, role, token_hash,"
        " invited_by, expires_at) values ($1, $2, 'viewer', sha256($2::text::bytea),"
        " $3, now() + interval '1 day') returning id",
        ids["tenant"],
        ids["invitation_token"],
        people["owner"]["id"],
    )
    return {"ids": {k: str(v) for k, v in ids.items()}, "owner": people["owner"]}


@pytest.fixture(scope="module")
def world():
    tag = uuid.uuid4().hex[:10]
    users: list[uuid.UUID] = []

    async def build() -> dict:
        op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
        try:
            return {
                "a": await _stock(op, "a", tag, users),
                "b": await _stock(op, "b", tag, users),
            }
        finally:
            await op.close()

    async def teardown(tenants: list[str]) -> None:
        op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
        try:
            for tid in tenants:
                await op.execute(
                    "delete from public.tenants where id = $1", uuid.UUID(tid)
                )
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
        asyncio.run(teardown([data["a"]["ids"]["tenant"], data["b"]["ids"]["tenant"]]))


@pytest.fixture
async def api(jwks):
    from httpx import ASGITransport, AsyncClient

    from api.deps.current_user import set_jwks
    from api.security import security_events

    set_jwks(jwks)
    # A client address of its own: the per-address limiter is module state.
    host = f"198.51.100.{random.randint(1, 254)}"
    async with AsyncClient(
        transport=ASGITransport(app=create_app(), client=(host, 4000)),
        base_url="http://testserver",
    ) as ac:
        yield ac
    await security_events.drain()


def _headers(
    token_factory, person: dict, tenant_id: str, request_id: str | None = None
):
    token = token_factory(user_id=person["id"], email=person["email"])
    h = {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant_id)}
    if request_id:
        h["X-Request-Id"] = request_id
    return h


async def _send(api, req: Req, headers: dict[str, str]):
    method, url, body = req
    if isinstance(body, dict) and "file" in body:  # the one multipart route
        fields = {k: v for k, v in body.items() if k != "file"}
        files = {"file": ("x.png", body["file"], "image/png")}
        return await api.request(method, url, data=fields, files=files, headers=headers)
    return await api.request(method, url, json=body, headers=headers)


def _assert_no_leak(response, foreign: set[str], what: str) -> None:
    leaked = sorted(x for x in foreign if x in response.text)
    assert not leaked, f"{what}: tenant-B ids {leaked} appear in {response.text}"


# ---------------------------------------------------------------------------
# The sweep
# ---------------------------------------------------------------------------


def test_every_route_is_swept() -> None:
    missing = sorted(set(SWEPT) - set(PROBES))
    stale = sorted(set(PROBES) - set(SWEPT))
    assert not missing, (
        f"routes with no cross-tenant probe: {missing}. Add a PROBES entry saying "
        "how to aim each at a tenant-B identifier before the route ships."
    )
    assert not stale, f"PROBES names routes that are not in the table: {stale}"
    for op in SWEPT:
        probe = PROBES[op]
        assert probe.plain or probe.ids, f"{op}: a probe must send something"
        if "{" in ROUTES[op].path:
            assert probe.ids, f"{op} has a path identifier but no identifier probe"


def test_operation_count() -> None:
    print(f"\ncross-tenant sweep covers {len(SWEPT)} operations: {SWEPT}")
    assert len(SWEPT) == EXPECTED_OPERATIONS, (
        f"the sweep covers {len(SWEPT)} operations, the docstring claims "
        f"{EXPECTED_OPERATIONS}: update both (SC-001 is claimed against it)"
    )


@pytest.mark.parametrize("op", SWEPT)
async def test_cross_tenant(op: str, api, world, token_factory) -> None:
    probe = PROBES.get(op)
    if probe is None:
        pytest.fail(f"{op} has no PROBES entry: it is not swept")
    route = ROUTES[op]
    method = op.split(" ", 1)[0]
    a, b = world["a"], world["b"]
    foreign = set(b["ids"].values())

    def check_shape(req: Req) -> None:
        assert req[0] == method, f"{op}: probe sends {req[0]}"
        path = req[1].split("?", 1)[0]
        assert route.path_regex.match(path), f"{op}: probe aims at {path}"

    if probe.plain is not None:
        req = probe.plain(a["ids"])
        check_shape(req)
        h = _headers(token_factory, a["owner"], a["ids"]["tenant"])
        r = await _send(api, req, {**h, **probe.headers})
        assert r.status_code < 400, f"{op}: plain request refused: {r.text}"
        _assert_no_leak(r, foreign, op)
        if probe.expect_own:
            assert a["ids"][probe.expect_own] in r.text, (
                f"{op}: tenant A's own {probe.expect_own} is missing -- an empty "
                f"answer would make the no-leak check vacuous: {r.text}"
            )

    for build in probe.ids:
        unknown = {k: str(uuid.uuid4()) for k in b["ids"]}
        cross_req, unknown_req = build(b["ids"]), build(unknown)
        check_shape(cross_req)
        rid = f"sweep-{uuid.uuid4()}"
        headers = _headers(token_factory, a["owner"], a["ids"]["tenant"], rid)
        headers.update(probe.headers)
        cross = await _send(api, cross_req, headers)
        blind = await _send(api, unknown_req, headers)
        if "{" in route.path:
            assert cross.status_code in (
                403,
                404,
            ), f"{op}: a tenant-B identifier answered {cross.status_code}: {cross.text}"
        assert cross.status_code < 500, f"{op}: {cross.status_code} {cross.text}"
        assert (
            cross.status_code,
            cross.headers.get("content-type"),
            cross.content,
        ) == (
            blind.status_code,
            blind.headers.get("content-type"),
            blind.content,
        ), (
            f"{op}: tenant-B id and unknown id answer differently:\n"
            f"  B:       {cross.status_code} {cross.text}\n"
            f"  unknown: {blind.status_code} {blind.text}"
        )
        _assert_no_leak(cross, foreign, op)
        if op in ANALYSIS_ROUTES:
            # T056: a refused analysis request must not merely omit tenant-B
            # ids -- it must carry no figure, no record count and no filter set
            # at all. A 200 that echoed the requested filter set would already
            # fail `_assert_no_leak`, but these keys are the named assertion.
            assert cross.status_code in (403, 404), f"{op}: {cross.status_code}"
            disclosed = sorted(set(DISCLOSURE_KEYS) & set(cross.json()))
            assert not disclosed, f"{op}: refused but disclosed {disclosed}"


ANALYSIS_ROUTES = {
    "GET /analysis/comparison",
    "GET /analysis/dashboard/executive",
}
DISCLOSURE_KEYS = ("figures", "record_counts", "filters", "snapshot", "state")


@pytest.mark.parametrize("op", sorted(ANALYSIS_ROUTES))
async def test_analysis_answer_carries_only_its_own_filter_set(
    op: str, api, world, token_factory
) -> None:
    """The positive control for the no-disclosure assertion above: an
    in-tenant analysis answer DOES echo a filter set, and it is tenant A's."""
    a, b = world["a"], world["b"]
    url = f"{op.split(' ', 1)[1]}?{_AQ}&competitor_ids={a['ids']['company']}"
    h = _headers(token_factory, a["owner"], a["ids"]["tenant"])
    r = await _send(api, ("GET", url, None), h)
    assert r.status_code == 200, f"{op}: {r.status_code} {r.text}"
    _assert_no_leak(r, set(b["ids"].values()), op)
    assert r.json()["filters"]["competitor_ids"] == [a["ids"]["company"]]


# ---------------------------------------------------------------------------
# The acting-tenant switch (US1 scenario 2, G3)
# ---------------------------------------------------------------------------

_SWITCH_LISTS = sorted(
    op
    for op in SWEPT
    if op.startswith("GET ")
    and "{" not in ROUTES[op].path
    and op != "GET /me"
    and PROBES[op].plain is not None
)

_TENANT_ROWS = (
    "select id::text from public.tenants where id = $1"
    + "".join(
        f" union all select id::text from public.{t} where tenant_id = $1"
        for t in (
            "regions",
            "user_assignments",
            "product_categories",
            *md.TABLES.values(),
        )
    )
    + " union all select user_id::text from public.memberships where tenant_id = $1"
)


def _row_keys(body: Any) -> set[str]:
    if isinstance(body, dict) and "latest_changes" in body:  # the dashboard
        rows = [*body["companies"], *body["latest_changes"]]
    else:
        rows = body["items"] if isinstance(body, dict) and "items" in body else [body]
    return {str(r.get("id") or r.get("user_id")) for r in rows if isinstance(r, dict)}


async def test_acting_tenant_switch(api, token_factory) -> None:
    assert _SWITCH_LISTS, "no list operations found to switch over"
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        dual = await op.fetchval(
            "select id from auth.users where email = 'dual@acme.example'"
        )
        tenants = {
            slug: await op.fetchval(
                "select id from public.tenants where slug = $1", slug
            )
            for slug in ("acme", "globex")
        }
        rows = {
            slug: {r[0] for r in await op.fetch(_TENANT_ROWS, tid)}
            for slug, tid in tenants.items()
        }
    finally:
        await op.close()
    assert dual and all(tenants.values()), "seed is missing dual@acme.example"
    person = {"id": dual, "email": "dual@acme.example"}
    other = {"acme": "globex", "globex": "acme"}

    both = 0
    for list_op in _SWITCH_LISTS:
        req = PROBES[list_op].plain({})
        seen: dict[str, set[str]] = {}
        for slug, tid in tenants.items():
            r = await _send(api, req, _headers(token_factory, person, tid))
            if r.status_code == 403:
                continue
            assert r.status_code == 200, f"{list_op} as dual in {slug}: {r.text}"
            # Shared rows (the dual person's own user id) are not the other
            # tenant's; everything else of the other tenant is.
            foreign = rows[other[slug]] - rows[slug]
            _assert_no_leak(r, foreign, f"{list_op} acting in {slug}")
            keys = _row_keys(r.json())
            assert keys <= rows[slug], (
                f"{list_op} acting in {slug} returned rows not of {slug}: "
                f"{sorted(keys - rows[slug])}"
            )
            seen[slug] = keys
        # A list empty in both (the seed holds no headcount rows) proves nothing,
        # so it is not counted; every non-empty one must change completely.
        if len(seen) == 2 and (seen["acme"] or seen["globex"]):
            both += 1
            shared = seen["acme"] & seen["globex"]
            assert not shared, f"{list_op}: rows {shared} survived the switch"
    assert both >= 1, "no list was non-empty in both tenants: the switch proved nothing"

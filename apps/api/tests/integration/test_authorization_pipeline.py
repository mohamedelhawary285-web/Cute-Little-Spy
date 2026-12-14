"""The shared authorization pipeline, end to end (spec 001 T027-T036).

Every tenant-scoped endpoint in every story passes through this chain, so these
assertions are the ones that stop an entire class of bug rather than one route's
worth. They run against the committed `supabase/seed.sql` fixtures -- two active
tenants, one suspended, one person per role, and one person holding DIFFERENT
roles in two tenants -- because the app opens its own `api_user` connection and
cannot see a rolled-back test transaction.

The case worth naming is `dual@acme.example`: an Analyst in `acme` and a Viewer
in `globex`. Any code that treats a role as a property of a *person* rather than
of a *membership* passes every other test here and fails that one.
"""

from __future__ import annotations

import os
from typing import Any

import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)


@pytest.fixture
async def seeded() -> dict[str, Any]:
    """Tenant and user ids from the committed seed, read with an admin connection."""
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        tenants = {
            r["slug"]: r["id"]
            for r in await conn.fetch("select id, slug from public.tenants")
        }
        users = {
            r["email"]: r["id"]
            for r in await conn.fetch("select id, email from auth.users")
        }
        return {"tenants": tenants, "users": users}
    finally:
        await conn.close()


@pytest.fixture
async def api(jwks):
    """The app, with the test JWKS installed so RS256 verification is real."""
    from httpx import ASGITransport, AsyncClient

    from api.deps.current_user import set_jwks
    from api.main import create_app

    set_jwks(jwks)
    app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as ac:
        yield ac


def _auth(token: str, tenant_id: Any | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if tenant_id is not None:
        headers["X-Tenant-Id"] = str(tenant_id)
    return headers


# ---------------------------------------------------------------------------
# Liveness and readiness take no part in the pipeline (contract §2.1)
# ---------------------------------------------------------------------------


async def test_healthz_needs_no_token_and_no_tenant(api) -> None:
    r = await api.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


async def test_readyz_reports_the_database(api) -> None:
    r = await api.get("/readyz")
    assert r.status_code == 200, r.text
    assert r.json() == {"status": "ready"}


async def test_every_response_echoes_a_request_id(api) -> None:
    r = await api.get("/healthz", headers={"X-Request-Id": "abc-123"})
    assert r.headers["X-Request-Id"] == "abc-123"
    # Absent on the way in, generated on the way out, so a log line always has
    # one to quote.
    r2 = await api.get("/healthz")
    assert r2.headers.get("X-Request-Id")


# ---------------------------------------------------------------------------
# current_user: one refusal for every token failure
# ---------------------------------------------------------------------------


async def test_no_token_is_unauthenticated(api, seeded, problem_json) -> None:
    r = await api.get(
        "/tenant", headers={"X-Tenant-Id": str(seeded["tenants"]["acme"])}
    )
    problem_json(r, 401, "unauthenticated")


async def test_a_garbage_token_is_unauthenticated(api, seeded, problem_json) -> None:
    r = await api.get("/tenant", headers=_auth("not-a-jwt", seeded["tenants"]["acme"]))
    problem_json(r, 401, "unauthenticated")


async def test_an_unknown_kid_is_refused_not_refetched(
    api, seeded, token_factory, problem_json
) -> None:
    """A malformed token must not drive outbound fetch traffic.

    Refetching the JWKS on an unknown `kid` hands an unauthenticated caller a
    denial-of-service primitive against the API's own key endpoint.
    """
    token = token_factory(
        user_id=seeded["users"]["owner@acme.example"], kid="who-is-this"
    )
    r = await api.get("/tenant", headers=_auth(token, seeded["tenants"]["acme"]))
    problem_json(r, 401, "unauthenticated")


async def test_an_expired_token_is_unauthenticated(
    api, seeded, token_factory, problem_json
) -> None:
    token = token_factory(user_id=seeded["users"]["owner@acme.example"], expires_in=-60)
    r = await api.get("/tenant", headers=_auth(token, seeded["tenants"]["acme"]))
    problem_json(r, 401, "unauthenticated")


async def test_a_token_for_another_audience_is_unauthenticated(
    api, seeded, token_factory, problem_json, signing_key
) -> None:
    """The audience claim is checked, so a token minted for another one is refused.

    The issuer's access tokens carry `aud: "authenticated"`, and PyJWT
    REFUSES a token that carries an `aud` claim when the decode names no
    audience -- so a decode that expected none would refuse every real user
    of a deployment, while the suite stayed green because its tokens carried
    no `aud` at all. Naming the audience fixes that; this is the other half,
    the assertion that the audience is actually enforced: a token minted for
    a different audience must not be accepted.
    """
    import time

    import jwt

    now = int(time.time())
    token = jwt.encode(
        {
            "sub": str(seeded["users"]["owner@acme.example"]),
            "aud": "some-other-audience",
            "role": "authenticated",
            "aal": "aal1",
            "iat": now,
            "exp": now + 3600,
        },
        signing_key,
        algorithm="RS256",
        headers={"kid": "spec-001-test-key"},
    )
    r = await api.get("/tenant", headers=_auth(token, seeded["tenants"]["acme"]))
    problem_json(r, 401, "unauthenticated")


async def test_a_token_carrying_the_expected_audience_is_accepted(
    api, seeded, token_factory, problem_json
) -> None:
    """The positive half: the issuer's own token shape is served, not refused."""
    token = token_factory(user_id=seeded["users"]["owner@acme.example"])
    r = await api.get("/tenant", headers=_auth(token, seeded["tenants"]["acme"]))
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------------------
# active_tenant: the four outcomes (T034, FR-007, FR-010)
# ---------------------------------------------------------------------------


async def test_a_missing_tenant_header_is_400_never_a_default(
    api, seeded, token_factory, problem_json
) -> None:
    """FR-007. Not resolved to a sole membership, not to `last_tenant_id`.

    `owner@acme.example` has exactly one membership, so a convenience fallback
    would succeed here -- which is why this assertion uses that user. A 200
    would mean the API had guessed.
    """
    token = token_factory(user_id=seeded["users"]["owner@acme.example"])
    r = await api.get("/tenant", headers={"Authorization": f"Bearer {token}"})
    problem_json(r, 400, "tenant_header_missing")


async def test_a_tenant_the_caller_does_not_belong_to_is_403(
    api, seeded, token_factory, problem_json
) -> None:
    token = token_factory(user_id=seeded["users"]["owner@acme.example"])
    r = await api.get("/tenant", headers=_auth(token, seeded["tenants"]["globex"]))
    problem_json(
        r,
        403,
        "tenant_not_member",
        must_not_contain=[str(seeded["tenants"]["globex"]), "globex", "Globex"],
    )


async def test_a_tenant_that_does_not_exist_is_the_same_403(
    api, seeded, token_factory, problem_json
) -> None:
    """FR-010: one path, no existence leak.

    The body, the status and the shape must be identical to the
    not-a-member case, or a caller can enumerate tenants by probing.
    """
    token = token_factory(user_id=seeded["users"]["owner@acme.example"])
    absent = "00000000-0000-4000-8000-000000000000"
    r = await api.get("/tenant", headers=_auth(token, absent))
    body = problem_json(r, 403, "tenant_not_member")

    r2 = await api.get("/tenant", headers=_auth(token, seeded["tenants"]["globex"]))
    body2 = problem_json(r2, 403, "tenant_not_member")
    assert {k: v for k, v in body.items() if k != "instance"} == {
        k: v for k, v in body2.items() if k != "instance"
    }, "a non-existent tenant must be indistinguishable from one you cannot reach"


async def test_a_suspended_tenant_is_423(
    api, seeded, token_factory, problem_json
) -> None:
    """Membership exists, status is suspended -- distinct from not-a-member.

    This is the pair `app.has_membership` and `app.is_member` exist to tell
    apart (D38): has_membership ignores status, is_member requires active.
    """
    token = token_factory(user_id=seeded["users"]["owner@dormant.example"])
    r = await api.get("/tenant", headers=_auth(token, seeded["tenants"]["dormant"]))
    problem_json(r, 423, "tenant_suspended")


async def test_a_malformed_tenant_header_leaks_nothing(
    api, seeded, token_factory, problem_json
) -> None:
    token = token_factory(user_id=seeded["users"]["owner@acme.example"])
    r = await api.get("/tenant", headers=_auth(token, "not-a-uuid"))
    problem_json(r, 403, "tenant_not_member")


async def _globex_price_id() -> Any:
    """The one approved price globex holds in the committed seed."""
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        price_id = await conn.fetchval(
            """
            select p.id from public.prices p
              join public.tenants t on t.id = p.tenant_id
             where t.slug = 'globex' and p.review_state = 'approved'
             order by p.id limit 1
            """
        )
    finally:
        await conn.close()
    assert price_id is not None, "the seed is expected to hold an approved globex price"
    return price_id


async def test_an_unknown_or_other_tenant_id_is_the_same_404(
    api, seeded, token_factory, problem_json
) -> None:
    """T049 / FR-007: an id outside the caller's tenant does not exist for them.

    An id that names nothing and an id that names ANOTHER tenant's row must
    give the same status and the same body, or the difference confirms the
    other tenant's row exists. The control proves the id is real: its own
    tenant reads it.
    """
    globex_price = await _globex_price_id()
    acme_owner = token_factory(user_id=seeded["users"]["owner@acme.example"])
    acme = seeded["tenants"]["acme"]

    r_other = await api.get(f"/prices/{globex_price}", headers=_auth(acme_owner, acme))
    other = problem_json(
        r_other, 404, "not_found", must_not_contain=[str(globex_price), "globex"]
    )

    absent = "00000000-0000-4000-8000-0000000000aa"
    r_absent = await api.get(f"/prices/{absent}", headers=_auth(acme_owner, acme))
    missing = problem_json(r_absent, 404, "not_found")

    assert {k: v for k, v in other.items() if k != "instance"} == {
        k: v for k, v in missing.items() if k != "instance"
    }, "another tenant's id must be indistinguishable from an id that names nothing"

    globex_owner = token_factory(user_id=seeded["users"]["owner@globex.example"])
    r_own = await api.get(
        f"/prices/{globex_price}",
        headers=_auth(globex_owner, seeded["tenants"]["globex"]),
    )
    assert r_own.status_code == 200, r_own.text
    assert r_own.json()["id"] == str(globex_price)


async def test_problem_detail_follows_accept_language(
    api, seeded, token_factory, problem_json
) -> None:
    """T028: `detail` is localised; the slug, status and title are not.

    The header chooses a language and is never an authorization input: the
    same request in both languages gets the same status and slug.
    """
    from api.problems import DETAILS

    token = token_factory(user_id=seeded["users"]["owner@dormant.example"])
    headers = _auth(token, seeded["tenants"]["dormant"])

    r_ar = await api.get(
        "/tenant", headers={**headers, "Accept-Language": "ar-SA,en;q=0.5"}
    )
    body_ar = problem_json(r_ar, 423, "tenant_suspended")
    assert body_ar["detail"] == DETAILS["ar"]["tenant_suspended"]
    assert r_ar.headers["Content-Language"] == "ar"
    assert "Accept-Language" in r_ar.headers.get("Vary", "")

    r_en = await api.get("/tenant", headers=headers)
    body_en = problem_json(r_en, 423, "tenant_suspended")
    assert body_en["detail"] == DETAILS["en"]["tenant_suspended"]
    assert r_en.headers["Content-Language"] == "en"
    assert body_ar["title"] == body_en["title"]


# ---------------------------------------------------------------------------
# require_role, and the RLS injection behind it
# ---------------------------------------------------------------------------


async def test_a_permitted_role_reads_its_own_tenant(
    api, seeded, token_factory
) -> None:
    token = token_factory(user_id=seeded["users"]["viewer@acme.example"])
    r = await api.get("/tenant", headers=_auth(token, seeded["tenants"]["acme"]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["slug"] == "acme"
    assert body["role"] == "viewer"
    # Proof the RLS injection worked: the row came back through a policy that
    # consults app.current_uid(), which is only set by the per-request
    # transaction's claims. Without it the query returns nothing.
    assert body["id"] == str(seeded["tenants"]["acme"])


async def test_a_field_supervisor_is_refused_this_route(
    api, seeded, token_factory, problem_json
) -> None:
    """The role matrix (contract §3) has no Field Supervisor cell for tenant
    settings, so the gate refuses -- by naming roles explicitly, never by an
    ordinal comparison (FR-025)."""
    token = token_factory(user_id=seeded["users"]["supervisor@acme.example"])
    r = await api.get("/tenant", headers=_auth(token, seeded["tenants"]["acme"]))
    problem_json(r, 403, "forbidden")


async def test_role_is_a_property_of_the_membership_not_the_person(
    api, seeded, token_factory
) -> None:
    """`dual@acme.example` is an Analyst in acme and a Viewer in globex.

    The same token, two tenants, two different roles. Any implementation that
    cached the role against the user, or read it from the token, returns the
    same role twice and fails exactly here.
    """
    token = token_factory(user_id=seeded["users"]["dual@acme.example"])

    in_acme = await api.get("/tenant", headers=_auth(token, seeded["tenants"]["acme"]))
    assert in_acme.status_code == 200, in_acme.text
    assert in_acme.json()["role"] == "analyst"

    in_globex = await api.get(
        "/tenant", headers=_auth(token, seeded["tenants"]["globex"])
    )
    assert in_globex.status_code == 200, in_globex.text
    assert in_globex.json()["role"] == "viewer"


# ---------------------------------------------------------------------------
# require_scope (T036, FR-037)
# ---------------------------------------------------------------------------


async def test_scope_exempts_the_unlimited_roles_explicitly(seeded) -> None:
    """Owner, Admin and Analyst are not scope-limited, and an unassigned Field
    Supervisor reaches nothing -- an empty assignment list is not a wildcard.

    Tested at the dependency rather than through a route, because no story
    endpoint takes a region id yet. The asymmetry is the point: for every
    non-supervisor role an empty list means "not applicable", and reading the
    two the same way would hand an unassigned supervisor the whole tenant.
    """
    from api.deps.active_tenant import TenantContext
    from api.deps.require_scope import require_scope
    from api.problems import ProblemException

    class _Req:
        class state:  # noqa: N801
            request_id = "test"

    region = seeded["tenants"]["acme"]  # any uuid; it is the membership that decides

    for role in ("owner", "admin", "analyst"):
        ctx = TenantContext(tenant_id=seeded["tenants"]["acme"], role=role)
        assert await require_scope(_Req(), ctx, None) is ctx

    unassigned = TenantContext(
        tenant_id=seeded["tenants"]["acme"], role="field_supervisor", assignments=()
    )
    with pytest.raises(ProblemException) as exc:
        await require_scope(_Req(), unassigned, region)
    assert exc.value.slug == "out_of_scope"

    assigned = TenantContext(
        tenant_id=seeded["tenants"]["acme"],
        role="field_supervisor",
        assignments=(region,),
    )
    assert await require_scope(_Req(), assigned, region) is assigned


# ---------------------------------------------------------------------------
# Contract tagging (T032, contract §5)
# ---------------------------------------------------------------------------


async def test_every_route_carries_a_contract_status() -> None:
    """An untagged route is a route nobody decided the stability of."""
    from api.contract import stable_routes
    from api.main import create_app

    app = create_app()
    untagged = [
        f"{m} {r.path}"
        for r in app.routes
        for m in sorted(getattr(r, "methods", []) or [])
        if m not in ("HEAD", "OPTIONS")
        and getattr(r, "endpoint", None) is not None
        and not hasattr(r.endpoint, "__contract_status__")
        and not r.path.startswith(("/openapi", "/docs", "/redoc"))
    ]
    assert untagged == [], f"untagged routes: {untagged}"
    # /tenant is `stable`: its tables and RLS exist since spec 001, its shape
    # is frozen in the contract of record (http-api.md §2.3 marks it S), and
    # the pipeline proves it end to end -- so the frozen status is now honest
    # in code as well.
    assert "GET /tenant" in stable_routes(app)

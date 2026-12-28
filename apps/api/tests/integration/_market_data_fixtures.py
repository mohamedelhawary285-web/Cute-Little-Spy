"""Shared contract tables and fixtures for the spec-004 market-data API tests.

Imported by the six `test_market_data_*.py` files beside it, and by
`tests/test_cross_tenant_sweep.py` / `tests/test_role_matrix.py`, which put
this directory on `sys.path` for the purpose. Nothing here asserts anything:
it is the contract transcribed once, so a correction lands in one place.

**THE PATH TABLE (`PATHS`, `ITEM_PARAM`) is the one place to adjust** if the
implementation mounts a route somewhere other than `contracts/http-api.md`
says. Every test, and the sweep and matrix route keys, derive from it.

The fixture data is COMMITTED -- the app opens its own connection -- so
`world()` builds two tenants and one person per role under unique names and
deletes them afterwards, as `test_regions.py` does. A person a refusal was
recorded against stays (`security_events` RESTRICTs its actor).
"""

from __future__ import annotations

import contextlib
import itertools
import os
import uuid
from datetime import date, timedelta
from typing import Any

import asyncpg

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
ROLES = ("owner", "admin", "analyst", "viewer", "field_supervisor")
#: http-api.md:8 -- "write = Owner/Admin/Analyst, read = any member".
WRITERS = ("owner", "admin", "analyst")
#: Neither writes here: the Field Supervisor of `world()` holds no region.
READ_ONLY = ("viewer", "field_supervisor")
#: D66, D78: read by the analysis readers, so no Field Supervisor.
ANALYSIS_ONLY = ("campaigns", "headcount", "messaging", "reviews")
#: ADR 0020: a Field Supervisor sends these in, inside their regions.
PLACED = ("locations", "store-images", "promotions", "market-share")
BASE_CURRENCY = "SAR"

# ---------------------------------------------------------------------------
# THE PATH TABLE -- http-api.md §Dimensions, §Companies, §FX rates
# ---------------------------------------------------------------------------

#: slug -> collection path: the twelve dimensions, then companies. Each is
#: mounted at `/{slug}` (http-api.md: "`{dimension}` in `products`, ...").
PATHS: dict[str, str] = {
    slug: f"/{slug}"
    for slug in (
        *("products", "features", "prices", "market-share", "reviews"),
        *("messaging", "headcount", "locations", "store-images", "fx-rates"),
        *("campaigns", "promotions"),
        "companies",
    )
}
DIMENSIONS = tuple(d for d in PATHS if d != "companies")
RESOURCES = tuple(PATHS)

#: Path-parameter name of the item routes, by HTTP method. New resources use
#: `{id}`; prices and locations keep the spec-010 names (`{price_id}`,
#: `{location_id}`) for their reads AND their new writes (implementation
#: 3a9d57a). Adjust here if that changes.
_KEPT = {"prices": "price_id", "locations": "location_id"}
ITEM_PARAM: dict[str, dict[str, str]] = {m: _KEPT for m in ("GET", "PATCH", "DELETE")}

#: slug -> table (and `audit_log.entity_type`, which is `tg_table_name`).
TABLES = {d: d.replace("-", "_") for d in PATHS}


def item_key(method: str, resource: str) -> str:
    """The route-table key (`"PATCH /products/{id}"`) of an item operation."""
    param = ITEM_PARAM.get(method, {}).get(resource, "id")
    return f"{method} {PATHS[resource]}/{{{param}}}"


def operations() -> list[tuple[str, str, str]]:
    """Every market-data operation as (route key, resource, verb)."""
    out = []
    for res in RESOURCES:
        out += [
            (f"GET {PATHS[res]}", res, "list"),
            (item_key("GET", res), res, "read"),
            (f"POST {PATHS[res]}", res, "create"),
            (item_key("PATCH", res), res, "update"),
            (item_key("DELETE", res), res, "delete"),
        ]
    return out


# ---------------------------------------------------------------------------
# T042 filter table -- http-api.md "Filter parameters" (both sections)
# ---------------------------------------------------------------------------

_BY_PRODUCT = {"product_id": "product", "company_id": "company"}
#: resource -> {query parameter: the parent kind it names}.
FILTERS: dict[str, dict[str, str]] = {
    "products": {"company_id": "company"},
    "features": _BY_PRODUCT,
    "reviews": _BY_PRODUCT,
    "messaging": _BY_PRODUCT,
    "store-images": _BY_PRODUCT,
    "headcount": {"company_id": "company"},
    "market-share": {
        "company_id": "company",
        "product_id": "product",
        "region_id": "region",
    },
    "fx-rates": {"currency": "currency"},
    "prices": {"company_id": "company"},
    "locations": {"company_id": "company", "region_id": "region"},
    "campaigns": {"company_id": "company"},
    "promotions": {
        "company_id": "company",
        "campaign_id": "campaign",
        "product_id": "product",
    },
}
#: A parameter each list does NOT declare, so it must be ignored (not 422).
UNDECLARED: dict[str, str] = {
    **dict.fromkeys(("products", "features", "reviews"), "region_id"),
    **dict.fromkeys(("messaging", "store-images", "prices"), "region_id"),
    "headcount": "product_id",
    "market-share": "period_start",
    "fx-rates": "company_id",
    "locations": "period_start",
    "campaigns": "product_id",
    "promotions": "region_id",
}
#: Body fields of a create naming a parent, per variant (market-share has one
#: variant per subject: exactly one may be set).
PARENT_SETS: dict[str, tuple[dict[str, str], ...]] = {
    "companies": (),
    "fx-rates": (),
    "products": ({"company_id": "company"},),
    "headcount": ({"company_id": "company"},),
    "market-share": (
        {"subject_company_id": "company"},
        {"subject_product_id": "product"},
        {"subject_region_id": "region"},
    ),
    "locations": ({"region_id": "region", "company_id": "company"},),
    **{
        d: ({"product_id": "product"},)
        for d in ("features", "prices", "reviews", "messaging")
    },
    "store-images": ({"product_id": "product"},),
    "campaigns": ({"company_id": "company"},),
    "promotions": ({"company_id": "company", "campaign_id": "campaign"},),
}

# ---------------------------------------------------------------------------
# Bodies -- data-model.md §4 field lists; every write is `method='manual'`
# ---------------------------------------------------------------------------

_seq = itertools.count(1)


def create_body(
    res: str, refs: dict[str, Any], *, subject: str = "company", **over: Any
) -> dict[str, Any]:
    """A valid create body for `res`; `refs` maps parent kind -> id.

    Amounts travel as JSON strings, the lossless form of a decimal (a JSON
    number may be read through a binary float before the 4-decimal check).
    """
    n = next(_seq)
    ref = {k: str(v) for k, v in refs.items()}
    body: dict[str, Any] = {
        "companies": lambda: {"kind": "competitor", "name": f"Co {n}", "country": "SA"},
        "products": lambda: {
            "company_id": ref["company"],
            "sku": f"SKU-{n}",
            "name": f"Product {n}",
            "category": "widgets",
        },
        "features": lambda: {"product_id": ref["product"], "name": f"Feature {n}"},
        "prices": lambda: {
            "product_id": ref["product"],
            "amount": "12.5000",
            "currency": "SAR",
            "effective_from": "2026-12-05",
        },
        "market-share": lambda: {
            "value": "0.2500",
            "period": "2026-Q4",
            f"subject_{subject}_id": ref[subject],
        },
        "reviews": lambda: {"product_id": ref["product"], "rating": 4, "title": "ok"},
        "messaging": lambda: {
            "product_id": ref["product"],
            "channel": "web",
            "content": f"Message {n}",
        },
        "headcount": lambda: {
            "company_id": ref["company"],
            "count": 40 + n % 50,
            "as_of": "2026-12-01",
        },
        "locations": lambda: {
            "region_id": ref["region"],
            "name": f"Store {n}",
            "country": "SA",
            **({"company_id": ref["company"]} if "company" in ref else {}),
        },
        "store-images": lambda: {
            "product_id": ref["product"],
            "url": f"https://img.example/{n}.png",
        },
        "campaigns": lambda: {
            "company_id": ref["company"],
            "name": f"Campaign {n}",
            "channel": "Social media",
            "starts_on": "2026-12-01",
        },
        "promotions": lambda: {
            "company_id": ref["company"],
            "title": f"Offer {n}",
            "mechanic": "discount",
            "value": "20.0000",
            "value_kind": "percent",
            "starts_on": "2026-12-01",
            **{f"{k}_id": ref[k] for k in ("campaign", "product") if k in ref},
        },
        "fx-rates": lambda: {
            "currency": "USD",
            "rate_to_base": "3.7500",
            "valid_from": (date(2020, 1, 1) + timedelta(days=n)).isoformat(),
            "expected_base_currency": BASE_CURRENCY,
        },
    }[res]()
    body["method"] = "manual"
    body.update(over)
    return body


#: One harmless edit per resource: (field, new value).
EDITS: dict[str, tuple[str, Any]] = {
    "companies": ("name", "Renamed Co"),
    "products": ("name", "Renamed product"),
    "features": ("name", "Renamed feature"),
    "prices": ("amount", "13.2500"),
    "market-share": ("value", "0.3000"),
    "reviews": ("rating", 5),
    "messaging": ("content", "Edited"),
    "headcount": ("count", 77),
    "locations": ("name", "Renamed store"),
    "store-images": ("alt_text", "edited"),
    "campaigns": ("channel", "Television"),
    "promotions": ("mechanic", "bundle"),
    "fx-rates": ("rate_to_base", "3.8000"),
}


def patch_body(res: str) -> dict[str, Any]:
    field, value = EDITS[res]
    body = {field: value}
    if res == "fx-rates":  # http-api.md §FX rates: PATCH carries it too
        body["expected_base_currency"] = BASE_CURRENCY
    return body


def delete_headers(res: str, headers: dict[str, str]) -> dict[str, str]:
    """`DELETE /fx-rates/{id}` "MUST carry the `X-Expected-Base-Currency` header"."""
    if res == "fx-rates":
        return {**headers, "X-Expected-Base-Currency": BASE_CURRENCY}
    return headers


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@contextlib.asynccontextmanager
async def client(jwks):
    """The app under test. Each test file wraps this in its own `api` fixture:
    a fixture imported by name would shadow its own parameters (ruff F811)."""
    from httpx import ASGITransport, AsyncClient

    from api.deps.current_user import set_jwks
    from api.main import create_app
    from api.security import security_events

    set_jwks(jwks)
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://testserver"
    ) as ac:
        yield ac
    await security_events.drain()


#: One tenant holding an APPROVED row of every resource (fx_rates excepted:
#: it stays `draft`, being exempt from the review gate). $1 = a unique name,
#: $2 = the company's kind. Shared with `tests/test_cross_tenant_sweep.py`.
STOCK_SQL = """
with t as (insert into public.tenants (name, slug, country, base_currency, default_locale,
                                       status)
           values ($1::text, $1::text, 'SA', 'SAR', 'en', 'active') returning id),
     r as (insert into public.regions (tenant_id, name_en, name_ar, country)
           select id, $1, $1, 'SA' from t returning id),
     c as (insert into public.companies (tenant_id, kind, name, country, method, review_state)
           select id, $2::text, $1, 'SA', 'manual', 'approved' from t returning id),
     p as (insert into public.products (tenant_id, company_id, sku, name, category, method,
                                        review_state)
           select t.id, c.id, 'SW-1', $1, 'widgets', 'manual', 'approved' from t, c
           returning id),
     fx as (insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
            select id, 'SAR', 1, '2000-01-01', 'manual' from t returning id),
     pr as (insert into public.prices (tenant_id, product_id, amount, currency, effective_from,
                                       method, review_state)
            select t.id, p.id, 10, 'SAR', '2026-12-01', 'manual', 'approved' from t, p
            returning id),
     l as (insert into public.locations (tenant_id, region_id, company_id, name, country,
                                         method, review_state)
           select t.id, r.id, c.id, $1, 'SA', 'manual', 'approved' from t, r, c
           returning id),
     f as (insert into public.features (tenant_id, product_id, name, method, review_state)
           select t.id, p.id, $1, 'manual', 'approved' from t, p returning id),
     ms as (insert into public.market_share (tenant_id, value, period, subject_company_id,
                                             method, review_state)
            select t.id, 0.5, '2026-Q4', c.id, 'manual', 'approved' from t, c returning id),
     rv as (insert into public.revenue (tenant_id, product_id, amount, currency, period,
                                        method, review_state)
            select t.id, p.id, 5, 'SAR', '2026-Q4', 'manual', 'approved' from t, p
            returning id),
     rw as (insert into public.reviews (tenant_id, product_id, rating, method, review_state)
            select t.id, p.id, 3, 'manual', 'approved' from t, p returning id),
     m as (insert into public.messaging (tenant_id, product_id, channel, content, method,
                                         review_state)
           select t.id, p.id, 'web', $1, 'manual', 'approved' from t, p returning id),
     hc as (insert into public.headcount (tenant_id, company_id, count, as_of, method,
                                          review_state)
            select t.id, c.id, 9, '2026-12-01', 'manual', 'approved' from t, c returning id),
     si as (insert into public.store_images (tenant_id, product_id, url, method, review_state)
            select t.id, p.id, 'https://img.example/s.png', 'manual', 'approved' from t, p
            returning id),
     ca as (insert into public.campaigns (tenant_id, company_id, name, channel, starts_on,
                                          method, review_state)
            select t.id, c.id, $1, 'web', '2026-12-01', 'manual', 'approved' from t, c
            returning id),
     po as (insert into public.promotions (tenant_id, company_id, title, mechanic, starts_on,
                                           method, review_state)
            select t.id, c.id, $1, 'gift', '2026-12-01', 'manual', 'approved' from t, c
            returning id)
select t.id as tenant, r.id as region, c.id as company, p.id as product, fx.id as fx,
       pr.id as price, l.id as location, f.id as feature, ms.id as share,
       rv.id as revenue, rw.id as review, m.id as message, hc.id as headcount,
       si.id as image, ca.id as campaign, po.id as promotion
  from t, r, c, p, fx, pr, l, f, ms, rv, rw, m, hc, si, ca, po
"""
#: resource -> STOCK_SQL's column for its own row.
STOCK_KEY = {
    "companies": "company",
    "products": "product",
    "features": "feature",
    "prices": "price",
    "market-share": "share",
    "reviews": "review",
    "messaging": "message",
    "headcount": "headcount",
    "locations": "location",
    "store-images": "image",
    "fx-rates": "fx",
    "campaigns": "campaign",
    "promotions": "promotion",
}


async def _create_user(op: asyncpg.Connection, email: str) -> uuid.UUID:
    uid = uuid.uuid4()
    await op.execute(
        "insert into auth.users (id, instance_id, aud, role, email, encrypted_password,"
        " email_confirmed_at, created_at, updated_at, raw_app_meta_data,"
        " raw_user_meta_data) values ($1, '00000000-0000-0000-0000-000000000000',"
        " 'authenticated', 'authenticated', $2, '', now(), now(), now(), '{}', '{}')",
        uid,
        email,
    )
    return uid


@contextlib.asynccontextmanager
async def world(token_factory):
    """Tenants A and B, each a `STOCK_SQL` tenant (base SAR, a competitor
    company); A has one person per role, B an owner. `refs` are A's stock
    ids, `b_refs`/`b_rows` B's."""
    tag = uuid.uuid4().hex[:12]
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    stock = {
        side: dict(await op.fetchrow(STOCK_SQL, f"md-{side}-{tag}", "competitor"))
        for side in ("a", "b")
    }
    tenants = {side: stock[side]["tenant"] for side in stock}
    users, headers = {}, {}
    for role in (*ROLES, "owner_b"):
        email = f"{role.replace('_', '-')}-{tag}@market-data.example"
        uid = await _create_user(op, email)
        users[role] = uid
        tenant = tenants["b"] if role == "owner_b" else tenants["a"]
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            tenant,
            uid,
            "owner" if role == "owner_b" else role,
        )
        token = token_factory(user_id=uid, email=email)
        headers[role] = {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant)}
    b_rows = {res: stock["b"][key] for res, key in STOCK_KEY.items()}

    async def audit_rows(entity_id: Any, action: str | None = None) -> list[Any]:
        return await op.fetch(
            "select action, entity_type, entity_id, actor_id, created_at"
            " from public.audit_log where tenant_id = $1 and entity_id = $2"
            " and ($3::text is null or action = $3) order by id",
            tenants["a"],
            uuid.UUID(str(entity_id)),
            action,
        )

    async def count(res: str) -> int:
        return await op.fetchval(
            f"select count(*) from public.{TABLES[res]} where tenant_id = $1",
            tenants["a"],
        )

    try:
        yield {
            "op": op,
            "a": tenants["a"],
            "b": tenants["b"],
            "users": users,
            "h": headers,
            "refs": stock["a"],
            "b_refs": stock["b"],
            "b_rows": b_rows,
            "audit_rows": audit_rows,
            "count": count,
            "tag": tag,
        }
    finally:
        from api.security import security_events

        await security_events.drain()
        for tenant in tenants.values():
            await op.execute("delete from public.tenants where id = $1", tenant)
        await op.execute(
            """
            delete from auth.users u where u.id = any($1::uuid[])
               and not exists (select 1 from public.security_events s where s.actor_id = u.id)
               and not exists (select 1 from public.audit_log l where l.actor_id = u.id)
            """,
            list(users.values()),
        )
        await op.close()


async def create(api, world, res: str, role: str = "analyst", **over: Any) -> dict:
    """POST a valid row as `role` in tenant A and return the created body."""
    r = await api.post(
        PATHS[res],
        headers=world["h"][role],
        json=create_body(res, world["refs"], **over),
    )
    assert r.status_code == 201, f"POST {PATHS[res]}: {r.status_code} {r.text}"
    return r.json()


# ---------------------------------------------------------------------------
# Route-table entries for tests/test_cross_tenant_sweep.py and test_role_matrix.py
# ---------------------------------------------------------------------------

_HOLES = {k: f"{{{k}}}" for k in ("company", "product", "region", "campaign")}


def sweep_requests() -> dict[str, tuple]:
    """op -> (plain, expect_own, ids, extra headers). A request is (method,
    url, body); `{key}` placeholders take STOCK_SQL ids (tenant B's, or unknown
    ones). Creates name a tenant-B parent; companies and fx-rates have none,
    so theirs is a plain create in tenant A."""
    out: dict[str, tuple] = {}
    for res in RESOURCES:
        base, one = PATHS[res], f"{PATHS[res]}/{{{STOCK_KEY[res]}}}"
        filters = [
            ("GET", f"{base}?{param}={{{kind}}}", None)
            for param, kind in FILTERS.get(res, {}).items()
            if kind != "currency"
        ]
        creates = [
            ("POST", base, create_body(res, _HOLES, subject=next(iter(v.values()))))
            for v in PARENT_SETS[res]
        ]
        plain = None if creates else ("POST", base, create_body(res, {}))
        fx = {"X-Expected-Base-Currency": BASE_CURRENCY} if res == "fx-rates" else {}
        out[f"GET {base}"] = (
            ("GET", f"{base}?limit=200", None),
            STOCK_KEY[res],
            filters,
            {},
        )
        out[item_key("GET", res)] = (None, None, [("GET", one, None)], {})
        out[f"POST {base}"] = (plain, None, creates, {})
        out[item_key("PATCH", res)] = (
            None,
            None,
            [("PATCH", one, patch_body(res))],
            {},
        )
        out[item_key("DELETE", res)] = (None, None, [("DELETE", one, None)], fx)
    return out


def matrix_requests() -> dict[str, tuple[str, str, tuple]]:
    """op -> (area, matrix op, harmless request with `{unknown}`): reads are
    `market_data` (any member) or, for `ANALYSIS_ONLY`, `analysis`; writes `market_data_write` (FR-008), or
    `field_write` where the record has a place (`PLACED`, ADR 0020). A write
    names `review_state`, so an allowed role gets a 422 and nothing is stored."""
    probe = {"review_state": "draft"}
    out = {}
    for op, res, verb in operations():
        base, one = PATHS[res], f"{PATHS[res]}/{{unknown}}"
        readers = "analysis" if res in ANALYSIS_ONLY else "market_data"
        writers = "field_write" if res in PLACED else "market_data_write"
        out[op] = {
            "list": (readers, "R", ("GET", base, None)),
            "read": (readers, "R", ("GET", one, None)),
            "create": (writers, "C", ("POST", base, probe)),
            "update": (writers, "U", ("PATCH", one, probe)),
            "delete": ("market_data_write", "D", ("DELETE", one, None)),
        }[verb]
    return out

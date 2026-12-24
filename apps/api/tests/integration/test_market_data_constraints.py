"""Market-data constraints surfaced as problems (spec 004 T029; FR-004, FR-005, FR-009).

tasks.md T029: "pytest `apps/api/tests/test_market_data_constraints.py`: a
`market_share` with zero or multiple subjects -> `market_share_subject_invalid`
422; a subject in another tenant -> `cross_tenant_reference` 422; a second
`kind='own'` company -> `own_company_exists` 409; deleting a company with
products -> `company_in_use` 409 (FR-009, clarifications)."

Also the rest of http-api.md "New problem slugs" that a constraint raises
(`duplicate_sku`, `duplicate_fx_rate`), sql-interface.md §8's P0010 ->
`provenance_method_not_yet_supported`, and data-model.md §4.4's amount
precision: "amounts with more than four decimal places or more than 18 total
digits are rejected before storage, rather than rounding or silently
truncating them". Every refusal is checked to have stored nothing.

Written first, against the contract; paths from `_market_data_fixtures.py`.
"""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from _market_data_fixtures import (
    PARENT_SETS,
    PATHS,
    RESOURCES,
    TABLES,
    client,
    create,
    create_body,
    world,
)


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def md_world(token_factory):
    async with world(token_factory) as w:
        yield w


CONTRACTS = Path(__file__).resolve().parents[4] / "contracts"


def assert_published(method: str, path: str, status: int, slug: str) -> None:
    """The operation's published response for `status` names `slug`.

    The same schema-text check `test_market_data_crud.py` uses: the workspace
    carries no standalone JSON-Schema validator, and the regression is that the
    slug appeared nowhere in the document at all.
    """
    doc = json.loads((CONTRACTS / "openapi.foundation.json").read_text("utf-8"))
    published = json.dumps(doc["paths"][path][method]["responses"][str(status)])
    assert (
        f"/problems/{slug}" in published
    ), f"{method.upper()} {path} answers {slug} but its {status} does not publish it"


# ---------------------------------------------------------------------------
# market_share: exactly one subject (FR-009)
# ---------------------------------------------------------------------------

_SUBJECTS = ("company", "product", "region")


@pytest.mark.parametrize(
    "subjects", [(), ("company", "product"), ("product", "region"), _SUBJECTS]
)
async def test_market_share_needs_exactly_one_subject(
    api, md_world, problem_json, subjects
) -> None:
    # http-api.md: "exactly one of `subject_company_id` / `subject_product_id` /
    # `subject_region_id` MUST be set -> else `market_share_subject_invalid` 422."
    w, h = md_world, md_world["h"]["analyst"]
    before = await w["count"]("market-share")
    body = create_body("market-share", w["refs"])
    body.pop("subject_company_id")
    body.update({f"subject_{s}_id": str(w["refs"][s]) for s in subjects})
    r = await api.post(PATHS["market-share"], headers=h, json=body)
    problem_json(r, 422, "market_share_subject_invalid")
    assert await w["count"]("market-share") == before


async def test_a_patch_adding_a_second_subject_is_refused(
    api, md_world, problem_json
) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    row = await create(api, w, "market-share")
    r = await api.patch(
        f"{PATHS['market-share']}/{row['id']}",
        headers=h,
        json={"subject_region_id": str(w["refs"]["region"])},
    )
    problem_json(r, 422, "market_share_subject_invalid")
    stored = await w["op"].fetchrow(
        "select subject_company_id, subject_region_id from public.market_share"
        " where id = $1",
        uuid.UUID(row["id"]),
    )
    assert stored["subject_region_id"] is None


# ---------------------------------------------------------------------------
# A parent in another tenant (FR-004)
# ---------------------------------------------------------------------------

#: Resources whose parent columns carry a client UPDATE grant (sql-interface.md
#: §4 column grants): only these can be re-pointed by PATCH at all.
REPOINTABLE = {"locations", "market-share"}
_WITH_PARENTS = [(res, i) for res in RESOURCES for i, _ in enumerate(PARENT_SETS[res])]


@pytest.mark.parametrize(("res", "variant"), _WITH_PARENTS)
async def test_a_parent_in_another_tenant_is_a_cross_tenant_reference(
    api, md_world, problem_json, res, variant
) -> None:
    # http-api.md: "any composite-FK violation (e.g. product in another tenant)
    # -> `cross_tenant_reference` 422". Answered exactly as an unknown id.
    w = md_world
    fields = PARENT_SETS[res][variant]
    h = {**w["h"]["analyst"], "X-Request-Id": f"md-xt-{uuid.uuid4()}"}
    subject = next(iter(fields.values())) if res == "market-share" else "company"
    before = await w["count"](res)
    # A composite-FK violation is `cross_tenant_reference` generally, but 0063
    # names its cross-company keys *_same_company_*, which §4 maps to
    # `company_mismatch` -- the same answer for another tenant's id and an
    # unknown one, which is what this test asserts below.
    expected_slug = (
        "company_mismatch" if res == "sales-estimates" else "cross_tenant_reference"
    )
    answers = []
    for source in (w["b_refs"], {k: uuid.uuid4() for k in w["b_refs"]}):
        refs = {**w["refs"], **{kind: source[kind] for kind in fields.values()}}
        r = await api.post(
            PATHS[res], headers=h, json=create_body(res, refs, subject=subject)
        )
        problem_json(r, 422, expected_slug, must_not_contain=[str(w["b"])])
        answers.append(r.content)
    assert (
        answers[0] == answers[1]
    ), "another tenant's id answered unlike an unknown one"
    assert await w["count"](res) == before

    # Re-pointing an existing row at the other tenant's parent is refused too.
    row = await create(api, w, res, subject=subject)
    field, kind = next(iter(fields.items()))
    r = await api.patch(
        f"{PATHS[res]}/{row['id']}", headers=h, json={field: str(w["b_refs"][kind])}
    )
    if res in REPOINTABLE:
        problem_json(r, 422, expected_slug, must_not_contain=[str(w["b"])])
    elif res == "sales-estimates":
        # product_id IS in its UPDATE grant, so the cross-company key answers
        # (named *_same_company_*: company_mismatch, sql-interface §4).
        problem_json(r, 422, "company_mismatch", must_not_contain=[str(w["b"])])
    else:
        # A parent outside the UPDATE grant (data-model.md §1 rule 6) is not
        # editable at all: `validation_failed`, before any FK is consulted.
        problem_json(r, 422, "validation_failed", must_not_contain=[str(w["b"])])
    stored = await w["op"].fetchval(
        f"select {field} from public.{TABLES[res]} where id = $1", uuid.UUID(row["id"])
    )
    assert str(stored) == str(w["refs"][kind])


# ---------------------------------------------------------------------------
# Companies: one own company; a company with products cannot be deleted
# ---------------------------------------------------------------------------


async def test_a_second_own_company_is_refused(api, md_world, problem_json) -> None:
    # http-api.md §Companies: "A second `kind='own'` -> `own_company_exists` 409"
    w, h = md_world, md_world["h"]["admin"]
    await create(api, w, "companies", kind="own")
    r = await api.post(
        PATHS["companies"], headers=h, json=create_body("companies", {}, kind="own")
    )
    problem_json(r, 409, "own_company_exists")
    assert_published("post", "/companies", 409, "own_company_exists")
    # "`kind` change own<->competitor audited; own-uniqueness still enforced"
    competitor = await create(api, w, "companies")
    r = await api.patch(
        f"{PATHS['companies']}/{competitor['id']}", headers=h, json={"kind": "own"}
    )
    problem_json(r, 409, "own_company_exists")
    assert_published("patch", "/companies/{id}", 409, "own_company_exists")
    assert (
        await w["op"].fetchval(
            "select count(*) from public.companies where tenant_id = $1 and kind = 'own'",
            w["a"],
        )
        == 1
    )


async def test_a_company_with_products_cannot_be_deleted(
    api, md_world, problem_json
) -> None:
    # http-api.md §Companies: "Blocked if products reference it (FK restrict)
    # -> `company_in_use` 409"
    w, h = md_world, md_world["h"]["analyst"]
    company = await create(api, w, "companies")
    await create(api, w, "products", **{"company_id": company["id"]})
    r = await api.delete(f"{PATHS['companies']}/{company['id']}", headers=h)
    problem_json(r, 409, "company_in_use")
    assert_published("delete", "/companies/{id}", 409, "company_in_use")
    assert await w["op"].fetchval(
        "select exists (select 1 from public.companies where id = $1)",
        uuid.UUID(company["id"]),
    )
    actions = [a["action"] for a in await w["audit_rows"](company["id"])]
    assert "market_data.deleted" not in actions


# ---------------------------------------------------------------------------
# Uniqueness: sku per company, fx (currency, valid_from) per tenant
# ---------------------------------------------------------------------------


async def test_a_duplicate_sku_is_refused(api, md_world, problem_json) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    sku = f"DUP-{w['tag']}"
    await create(api, w, "products", sku=sku)
    before = await w["count"]("products")
    r = await api.post(
        PATHS["products"], headers=h, json=create_body("products", w["refs"], sku=sku)
    )
    problem_json(r, 409, "duplicate_sku")
    assert_published("post", "/products", 409, "duplicate_sku")
    assert await w["count"]("products") == before
    # The key is (tenant_id, company_id, sku): another company may reuse it.
    other = await create(api, w, "companies")
    await create(api, w, "products", sku=sku, company_id=other["id"])


async def test_a_duplicate_fx_rate_is_refused(api, md_world, problem_json) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    await create(api, w, "fx-rates", currency="EUR", valid_from="2026-03-01")
    before = await w["count"]("fx-rates")
    body = create_body(
        "fx-rates", {}, currency="EUR", valid_from="2026-03-01", rate_to_base="4.1"
    )
    problem_json(
        await api.post(PATHS["fx-rates"], headers=h, json=body),
        409,
        "duplicate_fx_rate",
    )
    assert_published("post", "/fx-rates", 409, "duplicate_fx_rate")
    assert await w["count"]("fx-rates") == before


# ---------------------------------------------------------------------------
# Provenance: manual only until spec 006 (P0010)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("method", ["mapped", "ai"])
@pytest.mark.parametrize("res", RESOURCES)
async def test_a_method_other_than_manual_is_not_yet_supported(
    api, md_world, problem_json, res, method
) -> None:
    # sql-interface.md §8: P0010 -> `provenance_method_not_yet_supported` 422.
    # Otherwise-valid provenance (upload id; confidence for `ai`), so only the
    # manual-only guard can be what refuses it.
    w, h = md_world, md_world["h"]["analyst"]
    extra = {"source_upload_id": str(uuid.uuid4()), "source_locator": "A1"}
    if method == "ai":
        extra["confidence"] = "0.90"
    before = await w["count"](res)
    body = create_body(res, w["refs"], method=method, **extra)
    r = await api.post(PATHS[res], headers=h, json=body)
    problem_json(r, 422, "provenance_method_not_yet_supported")
    assert await w["count"](res) == before


# ---------------------------------------------------------------------------
# Amount precision: <= 4 decimals, <= 18 digits, never rounded (data-model §4.4)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("amount", ["1.23456", "1234567890123456789", "0.00001"])
@pytest.mark.parametrize("res", ["prices", "revenue"])
async def test_an_over_precise_amount_is_refused_not_rounded(
    api, md_world, problem_json, res, amount
) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    before = await w["count"](res)
    body = create_body(res, w["refs"], amount=amount)
    problem_json(
        await api.post(PATHS[res], headers=h, json=body), 422, "validation_failed"
    )
    assert await w["count"](res) == before, "an over-precise amount was stored"


@pytest.mark.parametrize("amount", ["12345678901234.5678", "0.0001", "99"])
@pytest.mark.parametrize("res", ["prices", "revenue"])
async def test_an_amount_at_the_limit_is_stored_exactly(
    api, md_world, res, amount
) -> None:
    # 18 digits with 4 decimals is the boundary: accepted, stored as sent.
    w = md_world
    row = await create(api, w, res, amount=amount)
    stored = await w["op"].fetchval(
        f"select amount from public.{TABLES[res]} where id = $1", uuid.UUID(row["id"])
    )
    assert stored == Decimal(amount)
    assert Decimal(str(row["amount"])) == Decimal(amount)

"""Every FX write names the base it expects (spec 004 http-api.md §FX rates;
data-model.md §4.12; migration 0055).

http-api.md §FX rates: "`POST /fx-rates` and `PATCH /fx-rates/{id}` MUST
carry `expected_base_currency` in the JSON body; `DELETE /fx-rates/{id}` has
no body and MUST carry the `X-Expected-Base-Currency` header instead ... a
supplied value that differs from the current base -> `base_currency_moved`
409; no supplied value -> `expected_base_currency_required` 422. The caller
re-reads the new base and recomputes; the write is never silently re-anchored
or converted."

Every refusal is checked to have changed nothing: no row, no edit, no delete,
no audit entry. Written first, against the contract; paths from
`_market_data_fixtures.py`.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from _market_data_fixtures import (
    BASE_CURRENCY,
    PATHS,
    client,
    create,
    create_body,
    world,
)

FX = PATHS["fx-rates"]
WRONG_BASE = "USD"
assert WRONG_BASE != BASE_CURRENCY


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def md_world(token_factory):
    async with world(token_factory) as w:
        yield w


async def _state(w: dict, rid: str) -> tuple:
    row = await w["op"].fetchrow(
        "select rate_to_base, updated_at from public.fx_rates where id = $1",
        uuid.UUID(rid),
    )
    audits = len(await w["audit_rows"](rid))
    return (None if row is None else tuple(row), audits)


async def test_a_create_must_name_the_current_base(api, md_world, problem_json) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    before = await w["count"]("fx-rates")

    body = create_body("fx-rates", {})
    body.pop("expected_base_currency")
    problem_json(
        await api.post(FX, headers=h, json=body), 422, "expected_base_currency_required"
    )
    body = create_body("fx-rates", {}, expected_base_currency=WRONG_BASE)
    problem_json(await api.post(FX, headers=h, json=body), 409, "base_currency_moved")
    assert await w["count"]("fx-rates") == before

    row = await create(api, w, "fx-rates")  # names SAR, the tenant's base: 201
    assert row["currency"] == "USD"
    assert "expected_base_currency" not in row or row["expected_base_currency"] in (
        None,
        BASE_CURRENCY,
    )


async def test_an_edit_must_name_the_current_base(api, md_world, problem_json) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    row = await create(api, w, "fx-rates")
    url, before = f"{FX}/{row['id']}", await _state(w, row["id"])

    r = await api.patch(url, headers=h, json={"rate_to_base": "3.9000"})
    problem_json(r, 422, "expected_base_currency_required")
    r = await api.patch(
        url,
        headers=h,
        json={"rate_to_base": "3.9000", "expected_base_currency": WRONG_BASE},
    )
    problem_json(r, 409, "base_currency_moved")
    assert await _state(w, row["id"]) == before, "a refused edit changed the row"

    r = await api.patch(
        url,
        headers=h,
        json={"rate_to_base": "3.9000", "expected_base_currency": BASE_CURRENCY},
    )
    assert r.status_code == 200, r.text
    assert Decimal(str(r.json()["rate_to_base"])) == Decimal("3.9000")


async def test_a_delete_must_name_the_current_base_in_a_header(
    api, md_world, problem_json
) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    row = await create(api, w, "fx-rates")
    url, before = f"{FX}/{row['id']}", await _state(w, row["id"])

    problem_json(
        await api.delete(url, headers=h), 422, "expected_base_currency_required"
    )
    r = await api.delete(url, headers={**h, "X-Expected-Base-Currency": WRONG_BASE})
    problem_json(r, 409, "base_currency_moved")
    assert await _state(w, row["id"]) == before, "a refused delete changed the row"

    r = await api.delete(url, headers={**h, "X-Expected-Base-Currency": BASE_CURRENCY})
    assert r.status_code == 204, r.text
    assert (await _state(w, row["id"]))[0] is None


async def test_a_moved_base_refuses_a_write_computed_against_the_old_one(
    api, md_world, problem_json
) -> None:
    # "a rate computed as 'units of the old base' would otherwise commit,
    # unchanged, straight after a rebase" -- so the comparison is against the
    # base as it is NOW, re-read inside the write's own transaction.
    w, h = md_world, md_world["h"]["analyst"]
    row = await create(api, w, "fx-rates")
    await w["op"].execute(
        "update public.tenants set base_currency = 'AED' where id = $1", w["a"]
    )
    before = await _state(w, row["id"])
    body = create_body("fx-rates", {}, currency="EUR")  # still names SAR
    problem_json(await api.post(FX, headers=h, json=body), 409, "base_currency_moved")
    r = await api.patch(
        f"{FX}/{row['id']}",
        headers=h,
        json={"rate_to_base": "1.0100", "expected_base_currency": BASE_CURRENCY},
    )
    problem_json(r, 409, "base_currency_moved")
    assert await _state(w, row["id"]) == before

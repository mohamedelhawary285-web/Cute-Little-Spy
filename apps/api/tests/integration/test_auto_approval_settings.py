"""`PATCH /tenant`'s auto-approval fields (spec 005 T023; FR-011, US4).

The three settings are Owner-only and move ONLY through
`app.set_auto_approval` (0051), which audits each change as
`tenant.auto_approval_changed` -- never through the ordinary column
write, whose client grants 0051 revoked. The route therefore:

* accepts the three fields on the PATCH body (they left
  `TENANT_READ_ONLY`, whose comment pointed here);
* refuses a non-Owner sending ANY of them with `forbidden` 403, while an
  Admin sending only the existing fields keeps working (the contract's
  two-arm rule);
* validates the threshold to [0, 1] and the dimensions against the
  reviewable set (`validation_failed` 422), never passing either to the
  database to be checked;
* passes `null` for a field the body did not name, which is the
  function's own "leave unchanged" semantics.

Defaults on a fresh tenant are asserted against the database, not the
response: the spec extends `PATCH /tenant` only, and the frozen read
model of spec 001 is not widened here.
"""

from __future__ import annotations

import sys
import uuid
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import _market_data_fixtures as md  # noqa: E402


@pytest.fixture
async def api(jwks):
    async with md.client(jwks) as ac:
        yield ac


@pytest.fixture
async def ten_world(token_factory):
    async with md.world(token_factory) as w:
        yield w


async def _settings(w) -> tuple[bool, Decimal, list[str]]:
    row = await w["op"].fetchrow(
        """
        select auto_approve_enabled, ai_confidence_threshold,
               auto_approve_dimensions
          from public.tenants where id = $1
        """,
        w["a"],
    )
    return (
        row["auto_approve_enabled"],
        row["ai_confidence_threshold"],
        list(row["auto_approve_dimensions"] or []),
    )


async def _patch(api, w, role, body):
    return await api.patch("/tenant", headers=w["h"][role], json=body)


async def test_a_fresh_tenant_has_auto_approval_off_with_the_stock_threshold(
    ten_world,
):
    """US4 sc.1 / FR-011: off for every tenant until an Owner turns it on.
    The threshold keeps spec 001's NOT NULL default 0.90 (0028), and the
    dimension list starts empty."""
    w = ten_world
    enabled, threshold, dims = await _settings(w)
    assert enabled is False
    assert threshold == Decimal("0.90")
    assert dims == []


async def test_an_owner_sets_the_three_fields_and_the_change_is_audited(api, ten_world):
    """US4 sc.2's settings half: the enabling is audited as its OWN action
    (FR-011), with before and after, and the stored list is sorted and
    de-duplicated by the function."""
    w = ten_world
    r = await _patch(
        api,
        w,
        "owner",
        {
            "auto_approve_enabled": True,
            "ai_confidence_threshold": "0.75",
            "auto_approve_dimensions": ["prices", "companies", "prices"],
        },
    )
    assert r.status_code == 200, r.text
    enabled, threshold, dims = await _settings(w)
    assert enabled is True
    assert threshold == Decimal("0.75")
    assert dims == ["companies", "prices"]

    rows = await w["audit_rows"](w["a"], "tenant.auto_approval_changed")
    assert len(rows) == 1, "the enabling is one audited action"
    assert rows[0]["action"] == "tenant.auto_approval_changed"


async def test_an_admin_sending_any_of_the_three_is_refused(
    api, ten_world, problem_json
):
    """US4 sc.4: a non-Owner cannot enable it, whatever else the body
    names -- and nothing changes, not even partially."""
    w = ten_world
    r = await _patch(
        api,
        w,
        "admin",
        {"auto_approve_enabled": True, "ai_confidence_threshold": "0.10"},
    )
    problem_json(r, 403, "forbidden")
    enabled, threshold, dims = await _settings(w)
    assert (enabled, threshold, dims) == (False, Decimal("0.90"), [])
    assert await w["audit_rows"](w["a"], "tenant.auto_approval_changed") == []


async def test_an_admin_refusal_rolls_back_the_ordinary_field_written_first(
    api, ten_world, problem_json
):
    """The ordinary column write runs BEFORE the Owner check, in the same
    request transaction. The 403 must undo it: every 4xx rolls the request
    back, so the rename and its `tenant.settings_changed` row never land."""
    w = ten_world
    before = await w["op"].fetchval(
        "select name from public.tenants where id = $1", w["a"]
    )
    r = await _patch(
        api,
        w,
        "admin",
        {"name": f"Renamed {uuid.uuid4().hex[:6]}", "auto_approve_enabled": True},
    )
    problem_json(r, 403, "forbidden")
    after = await w["op"].fetchval(
        "select name from public.tenants where id = $1", w["a"]
    )
    assert after == before
    assert (await _settings(w))[0] is False
    assert await w["audit_rows"](w["a"], "tenant.settings_changed") == []


async def test_an_admin_sending_only_the_existing_fields_keeps_working(api, ten_world):
    """The contract's other arm: the PATCH route is still Owner+Admin for
    the settings it always had."""
    w = ten_world
    r = await _patch(api, w, "admin", {"name": f"Renamed {uuid.uuid4().hex[:6]}"})
    assert r.status_code == 200, r.text


async def test_a_viewer_never_reaches_the_tenant_patch(api, ten_world, problem_json):
    """The route's own gate is unchanged: Owner and Admin only."""
    w = ten_world
    r = await _patch(api, w, "viewer", {"auto_approve_enabled": True})
    problem_json(r, 403, "forbidden")


@pytest.mark.parametrize("threshold", ["1.5", "-0.01", "not-a-number"])
async def test_a_threshold_outside_zero_to_one_is_422(
    api, ten_world, problem_json, threshold
):
    w = ten_world
    r = await _patch(api, w, "owner", {"ai_confidence_threshold": threshold})
    problem_json(r, 422, "validation_failed")
    assert (await _settings(w))[1] == Decimal("0.90")


async def test_an_unknown_dimension_is_422(api, ten_world, problem_json):
    """The dimensions are validated against the reviewable set here, so
    the closed vocabulary never reaches the database to be probed."""
    w = ten_world
    r = await _patch(
        api,
        w,
        "owner",
        {"auto_approve_dimensions": ["prices", "warp-drives"]},
    )
    doc = problem_json(r, 422, "validation_failed")
    assert {"field": "auto_approve_dimensions", "code": "invalid"} in doc.get(
        "errors", []
    ), doc
    assert (await _settings(w))[2] == []


async def test_fx_rates_is_not_a_reviewable_dimension(api, ten_world, problem_json):
    """The review-exempt dimension is refused like any unknown one: it has
    no review lifecycle to auto-approve into."""
    w = ten_world
    r = await _patch(api, w, "owner", {"auto_approve_dimensions": ["fx-rates"]})
    problem_json(r, 422, "validation_failed")


async def test_one_field_alone_leaves_the_others_unchanged(api, ten_world):
    """The function's null-means-unchanged semantics, through the route:
    enabling names no threshold, so the threshold stays."""
    w = ten_world
    r = await _patch(api, w, "owner", {"auto_approve_enabled": True})
    assert r.status_code == 200, r.text
    enabled, threshold, dims = await _settings(w)
    assert (enabled, threshold, dims) == (True, Decimal("0.90"), [])


async def test_falsy_values_reach_the_setter_rather_than_reading_as_omitted(
    api, ten_world
):
    """Fields are picked by PRESENCE in the body, not truthiness: a
    threshold of 0 and an emptied dimension list are real changes, and
    must not fall into the function's null-means-unchanged arm."""
    w = ten_world
    r = await _patch(
        api,
        w,
        "owner",
        {"ai_confidence_threshold": "0.75", "auto_approve_dimensions": ["prices"]},
    )
    assert r.status_code == 200, r.text
    r = await _patch(
        api,
        w,
        "owner",
        {"ai_confidence_threshold": "0", "auto_approve_dimensions": []},
    )
    assert r.status_code == 200, r.text
    _, threshold, dims = await _settings(w)
    assert (threshold, dims) == (Decimal("0"), [])


async def test_disabling_is_the_same_audited_action(api, ten_world):
    """FR-011: enabling AND disabling are audited the same way; a call that
    changes nothing writes nothing."""
    w = ten_world
    r = await _patch(api, w, "owner", {"auto_approve_enabled": True})
    assert r.status_code == 200, r.text
    r = await _patch(api, w, "owner", {"auto_approve_enabled": False})
    assert r.status_code == 200, r.text
    rows = await w["audit_rows"](w["a"], "tenant.auto_approval_changed")
    assert len(rows) == 2, "one row per change, in the same transaction as it"

    # And a no-op change writes nothing.
    r = await _patch(api, w, "owner", {"auto_approve_enabled": False})
    assert r.status_code == 200, r.text
    assert len(await w["audit_rows"](w["a"], "tenant.auto_approval_changed")) == 2

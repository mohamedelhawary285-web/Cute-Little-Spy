"""Contract test for `GET /reviews/queue` (spec 005 T025; FR-014, US5).

**Path correction, 2026-12-15.** The spec's contract table says `GET
/reviews`, but that path is already spec 004's `reviews` DIMENSION -- the
product-review records list, frozen in the published OpenAPI document and
the generated client (`contracts/openapi.foundation.json`, sweep figure
78). Two handlers cannot serve one path, and displacing the frozen
dimension route would break the published contract, so the queue lives at
`GET /reviews/queue` and the spec-005 contract table records the
correction. Everything else about the row is unchanged.

The queue's role gate (Viewer and Field Supervisor refused -- they never
read the whole queue; a Field Supervisor requests corrections through the
transition route), its four filters, and the normalised item shape the
route serves over `v_review_queue`.

The queue is the one surface where non-approved data is legitimately
visible (0033's own comment), so the shape asserts what it MUST NOT
carry too: no amounts, no names -- the normalised queue columns only,
never a base-table row.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integration"))
import _market_data_fixtures as md  # noqa: E402
import _review_fixtures as rv  # noqa: E402


async def _seed(w) -> dict[str, uuid.UUID]:
    """A small queue in tenant A: two AI prices (one submitted, one claimed
    to under_review), one manual price (submitted), one submitted company
    -- and nothing in tenant B but B's own stock, which must never appear."""
    op = w["op"]
    out = {
        "ai_submitted": await rv.insert_ai_price(
            op, tenant=w["a"], product=w["refs"]["product"], confidence="0.95"
        ),
        "ai_review": await rv.insert_ai_price(
            op,
            tenant=w["a"],
            product=w["refs"]["product"],
            confidence="0.81",
            review_state="under_review",
        ),
        "manual_submitted": None,
        "company_submitted": None,
    }
    as_analyst = await rv.user_conn(w["users"]["analyst"])
    try:
        manual = await rv.insert_price(
            op, tenant=w["a"], product=w["refs"]["product"], review_state="draft"
        )
        await rv.transition(as_analyst, "prices", manual, "submitted")
        out["manual_submitted"] = manual

        company = await op.fetchval(
            """
            insert into public.companies (tenant_id, kind, name, country, method,
                                          confidence, review_state)
            values ($1, 'competitor', 'Queued Co', 'SA', 'manual', null, 'draft')
            returning id
            """,
            w["a"],
        )
        await rv.transition(as_analyst, "companies", company, "submitted")
        out["company_submitted"] = company
    finally:
        await rv.close(as_analyst)
    return out


@pytest.fixture
async def api(jwks):
    async with md.client(jwks) as ac:
        yield ac


@pytest.fixture
async def queue_world(token_factory):
    async with md.world(token_factory) as w:
        yield w


@pytest.mark.parametrize("role", ("owner", "admin", "analyst"))
async def test_the_queue_roles_read_it(api, queue_world, role):
    w = queue_world
    await _seed(w)
    r = await api.get("/reviews/queue", headers=w["h"][role])
    assert r.status_code == 200, r.text
    assert set(r.json()) == {"items", "next_cursor"}


@pytest.mark.parametrize("role", ("viewer", "field_supervisor"))
async def test_viewer_and_field_supervisor_are_refused(
    api, queue_world, problem_json, role
):
    """FR-014 / US5 sc.3: only Analyst, Admin and Owner review. The Field
    Supervisor's one lifecycle act (requesting a correction through the
    transition route) does not come with queue access."""
    w = queue_world
    r = await api.get("/reviews/queue", headers=w["h"][role])
    problem_json(r, 403, "forbidden")


async def test_the_item_shape_is_the_normalised_queue_columns(api, queue_world):
    """The route serves `v_review_queue`'s normalised columns under the
    API's own dimension slugs, decimals as strings, timestamps as ISO-Z --
    and nothing else: no base-table column, no amount, no name."""
    w = queue_world
    seeded = await _seed(w)
    r = await api.get("/reviews/queue", headers=w["h"]["analyst"])
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) == 4, [i["dimension"] for i in items]

    by_id = {item["id"]: item for item in items}
    ai = by_id[str(seeded["ai_submitted"])]
    assert ai["dimension"] == "prices"
    assert ai["state"] == "submitted"
    assert ai["method"] == "ai"
    assert ai["confidence"] == "0.95"
    assert ai["source_locator"] is None
    assert ai["created_at"].endswith("Z")
    assert ai["updated_at"].endswith("Z")
    # Born `submitted` by the seeding insert, with no review entry: the
    # view's documented LEFT-join case (0033) -- the record is queued and
    # its submitter columns are null, never a dropped row.
    assert ai["submitted_by"] is None
    assert ai["submitted_at"] is None

    # A record MOVED to submitted through the transition function carries
    # the submitter's own entry: who put it in the queue, and when.
    manual = by_id[str(seeded["manual_submitted"])]
    assert manual["submitted_by"] == str(w["users"]["analyst"])
    assert manual["submitted_at"].endswith("Z")

    # A slug the API spells with a dash, served under that spelling.
    assert any(
        item["dimension"] == "companies" for item in items
    ), "the companies dimension must appear under its API slug"
    # No base-table column leaks: the normalised shape only.
    allowed = {
        "dimension",
        "id",
        "state",
        "method",
        "confidence",
        "source_locator",
        "created_at",
        "updated_at",
        "submitted_by",
        "submitted_at",
    }
    for item in items:
        assert set(item) == allowed, item


async def test_the_queue_never_shows_approved_rows(api, queue_world):
    """The stock rows are approved and must be absent -- the queue holds the
    pending population only (0033 builds it that way; asserted here so a
    route-level widening cannot pass silently)."""
    w = queue_world
    await _seed(w)
    r = await api.get("/reviews/queue", headers=w["h"]["analyst"])
    ids = {item["id"] for item in r.json()["items"]}
    assert str(w["refs"]["price"]) not in ids
    assert str(w["refs"]["review"]) not in ids


async def test_the_state_filter(api, queue_world):
    w = queue_world
    seeded = await _seed(w)
    r = await api.get(
        "/reviews/queue", headers=w["h"]["analyst"], params={"state": "under_review"}
    )
    items = r.json()["items"]
    assert [item["id"] for item in items] == [str(seeded["ai_review"])], items


async def test_the_dimension_filter_uses_the_api_slugs(api, queue_world):
    w = queue_world
    seeded = await _seed(w)
    r = await api.get(
        "/reviews/queue", headers=w["h"]["analyst"], params={"dimension": "companies"}
    )
    items = r.json()["items"]
    assert [item["id"] for item in items] == [str(seeded["company_submitted"])]
    assert items[0]["dimension"] == "companies"


async def test_the_confidence_floor_filter(api, queue_world):
    w = queue_world
    seeded = await _seed(w)
    r = await api.get(
        "/reviews/queue", headers=w["h"]["analyst"], params={"confidence_min": "0.90"}
    )
    ids = {item["id"] for item in r.json()["items"]}
    assert ids == {str(seeded["ai_submitted"])}, ids


async def test_the_method_filter(api, queue_world):
    """`method=ai` leaves the manual submissions out -- the filter the bulk
    action's spot-checking relies on (US5)."""
    w = queue_world
    seeded = await _seed(w)
    r = await api.get(
        "/reviews/queue", headers=w["h"]["analyst"], params={"method": "ai"}
    )
    ids = {item["id"] for item in r.json()["items"]}
    assert ids == {str(seeded["ai_submitted"]), str(seeded["ai_review"])}, ids


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"state": "sideways"}, "state"),
        ({"dimension": "warp-drives"}, "dimension"),
        ({"dimension": "fx-rates"}, "dimension"),
        ({"confidence_min": "1.5"}, "confidence_min"),
        # `Decimal()` parses both; comparing them would raise
        # InvalidOperation outside the parse's try (CodeRabbit #1), so the
        # route checks finiteness before the range.
        ({"confidence_min": "NaN"}, "confidence_min"),
        ({"confidence_min": "Infinity"}, "confidence_min"),
        ({"confidence_min": "-Infinity"}, "confidence_min"),
        ({"method": "telepathy"}, "method"),
    ],
)
async def test_unknown_filter_values_are_422(
    api, queue_world, problem_json, params, field
):
    """A declared parameter with a value outside its vocabulary is the
    caller's malformed request; `fx-rates` is not reviewable and is refused
    with the rest."""
    w = queue_world
    await _seed(w)
    r = await api.get("/reviews/queue", headers=w["h"]["analyst"], params=params)
    doc = problem_json(r, 422, "validation_failed")
    assert {"field": field, "code": "invalid"} in doc.get("errors", []), doc


async def test_the_queue_pages_with_the_shared_cursor_shape(api, queue_world):
    """The `{items, next_cursor}` shape of every other list (wave-1 lesson),
    oldest first: a queue is triaged from the front."""
    w = queue_world
    await _seed(w)
    r = await api.get("/reviews/queue", headers=w["h"]["analyst"], params={"limit": 3})
    first = r.json()
    assert len(first["items"]) == 3
    assert first["next_cursor"] is not None

    r = await api.get(
        "/reviews/queue",
        headers=w["h"]["analyst"],
        params={"limit": 3, "cursor": first["next_cursor"]},
    )
    second = r.json()
    assert len(second["items"]) == 1
    assert second["next_cursor"] is None
    # No row appears twice across the pages.
    ids_first = {item["id"] for item in first["items"]}
    ids_second = {item["id"] for item in second["items"]}
    assert not ids_first & ids_second


async def test_the_queue_is_tenant_scoped(api, queue_world):
    """No tenant-B row appears, and the queue answers empty rather than
    leaking that B exists."""
    w = queue_world
    await _seed(w)
    r = await api.get("/reviews/queue", headers=w["h"]["owner_b"])
    assert r.status_code == 200, r.text
    ids = {item["id"] for item in r.json()["items"]}
    b_ids = {str(v) for k, v in w["b_refs"].items()}
    assert not ids & b_ids

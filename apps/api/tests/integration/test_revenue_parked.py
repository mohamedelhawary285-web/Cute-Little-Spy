"""D68 / A35: a revenue row left in the database is not reachable or queued."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import _market_data_fixtures as md  # noqa: E402


@pytest.fixture
async def api(jwks):
    async with md.client(jwks) as ac:
        yield ac


@pytest.fixture
async def world(token_factory):
    async with md.world(token_factory) as w:
        yield w


async def test_a_pending_revenue_row_is_not_in_the_review_queue(api, world) -> None:
    row = await world["op"].fetchval(
        "insert into public.revenue (tenant_id, product_id, amount, currency,"
        " period, method, review_state)"
        " values ($1, $2, 5, 'SAR', '2026-Q4', 'manual', 'submitted') returning id",
        world["a"],
        world["refs"]["product"],
    )
    queued = await world["op"].fetchval(
        "select count(*) from public.v_review_queue where entity_id = $1", row
    )
    assert queued == 1, "the row must reach the view, or this proves nothing"

    answer = await api.get("/reviews/queue", headers=world["h"]["owner"])
    assert answer.status_code == 200
    assert str(row) not in answer.text


@pytest.mark.parametrize("role", ["owner", "admin", "analyst", "viewer"])
async def test_the_revenue_routes_are_gone(api, world, role) -> None:
    for method in ("GET", "POST"):
        answer = await api.request(method, "/revenue", headers=world["h"][role])
        assert answer.status_code == 404

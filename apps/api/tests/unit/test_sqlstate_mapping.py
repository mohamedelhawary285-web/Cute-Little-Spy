"""SQLSTATE -> problem slug by the constraints' REAL names (sql-interface §5).

The mapper once matched `*parent_region_id*` patterns that no constraint
carries, so a blocked region delete answered `company_in_use`. These cases
pin it to the names `pg_constraint` actually holds; the integration test
below proves the names still exist.
"""

from __future__ import annotations

import os

import asyncpg
import pytest

from api.problems import _DELETE_BLOCKED_BY, map_sqlstate, reason_for_sqlstate


@pytest.mark.parametrize(
    ("constraint", "operation", "slug", "reason"),
    [
        ("regions_parent_fk", "DELETE", "region_in_use", None),
        ("user_assignments_region_fk", "DELETE", "region_in_use", None),
        ("products_tenant_company_fkey", "DELETE", "company_in_use", None),
        (
            "regions_parent_fk",
            "INSERT",
            "region_hierarchy_invalid",
            "cross_tenant_parent",
        ),
        (
            "regions_parent_fk",
            "UPDATE",
            "region_hierarchy_invalid",
            "cross_tenant_parent",
        ),
        ("user_assignments_region_fk", "INSERT", "cross_tenant_reference", None),
        ("something_else_fkey", "DELETE", "conflict", None),
    ],
)
def test_23503_maps_by_real_constraint_name(
    constraint, operation, slug, reason
) -> None:
    assert map_sqlstate("23503", constraint, operation) == slug
    assert reason_for_sqlstate("23503", constraint, operation) == reason


def test_region_errors_carry_their_reason() -> None:
    assert reason_for_sqlstate("P0006") == "cycle"
    assert reason_for_sqlstate("P0007") == "depth_exceeded"
    assert map_sqlstate("42501") == "forbidden"
    assert map_sqlstate("P0020") == "validation_failed"


async def test_every_mapped_constraint_exists() -> None:
    dsn = os.environ.get(
        "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
    )
    conn = await asyncpg.connect(dsn)
    try:
        names = {
            r["conname"]
            for r in await conn.fetch(
                "select conname from pg_constraint where contype = 'f'"
            )
        }
    finally:
        await conn.close()
    missing = set(_DELETE_BLOCKED_BY) - names
    assert not missing, f"mapped constraints not in the database: {sorted(missing)}"

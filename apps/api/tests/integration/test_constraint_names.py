"""The constraints `api.problems` maps by name still exist in the database.

A renamed constraint would silently fall back to a generic slug; this fails
instead. Needs the migrated database, so it lives here, not in `unit/`.
"""

from __future__ import annotations

import os

import asyncpg

from api.problems import _DELETE_BLOCKED_BY, _REGION_PARENT_FK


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
    missing = ({*_DELETE_BLOCKED_BY, _REGION_PARENT_FK}) - names
    assert not missing, f"mapped constraints not in the database: {sorted(missing)}"

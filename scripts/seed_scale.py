"""Apply the opt-in staging-scale seed (spec 010 T088, Wave 5b).

    pnpm run db:reset && pnpm run db:provision && pnpm run db:seed:scale

Reads `supabase/seeds/staging_scale.sql` and executes it as the migration role,
then prints the per-dimension counts so a load run can quote them. Never part
of the default reset: with this not run, the fixtures are exactly what they
were before.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DSN = "postgresql://postgres:postgres@localhost:54322/postgres"

#: Counted after the seed, one line each. Literal table names, never input.
DIMENSIONS = (
    "companies",
    "products",
    "features",
    "prices",
    "market_share",
    "locations",
    "revenue",
    "reviews",
    "messaging",
    "headcount",
    "store_images",
    "campaigns",
    "promotions",
    "fx_rates",
)


async def main() -> None:
    import asyncpg

    sql = (ROOT / "supabase" / "seeds" / "staging_scale.sql").read_text(
        encoding="utf-8"
    )
    conn = await asyncpg.connect(
        os.environ.get("SUPABASE_DB_URL", DEFAULT_DSN), statement_cache_size=0
    )
    try:
        await conn.execute(sql)
        # The server collects its statistics some time after a bulk load, and
        # until then the dashboard's query takes 2.3 s instead of 0.14 s.
        await conn.execute(
            "analyze " + ", ".join(f"public.{table}" for table in DIMENSIONS)
        )
        tenant = await conn.fetchval(
            "select id from public.tenants where slug = 'staging-scale'"
        )
        total = 0
        print(f"staging-scale tenant: {tenant}")
        for table in DIMENSIONS:
            count = await conn.fetchval(
                f"select count(*) from public.{table} where tenant_id = $1", tenant
            )
            total += count
            print(f"  {table:14} {count:7}")
        print(f"  {'TOTAL':14} {total:7} records")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())

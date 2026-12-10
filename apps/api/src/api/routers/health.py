"""Health and readiness (spec 001 T032).

No authentication and no `X-Tenant-Id` (contract §2.1). `/readyz` touches the
database because that is the whole question it answers -- a process that is up
but cannot reach Postgres is not ready, and reporting otherwise makes a
rolling deploy route traffic into a broken replica.
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from api.contract import contract
from api.db import get_pool

router = APIRouter(tags=["health"])


@router.get("/healthz", summary="Liveness")
@contract("stable")
async def healthz() -> dict[str, str]:
    """Liveness only: the process is running. It must not touch the database.

    A liveness probe that depended on Postgres would have the orchestrator
    restart every API pod during a database blip -- turning a brief dependency
    failure into a full outage.
    """
    return {"status": "ok"}


@router.get("/readyz", summary="Readiness")
@contract("stable")
async def readyz(response: Response) -> dict[str, str]:
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.fetchval("select 1")
    except Exception:
        # No detail: a readiness body is unauthenticated, so a connection
        # string or a Postgres message here would be published to anyone.
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable"}
    return {"status": "ready"}

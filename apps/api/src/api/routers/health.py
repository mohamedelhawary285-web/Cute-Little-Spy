"""Health and readiness (spec 001 T032; the JWKS readiness gate, A29).

No authentication and no `X-Tenant-Id` (contract §2.1). `/readyz` touches the
database because that is the whole question it answers -- a process that is up
but cannot reach Postgres is not ready, and reporting otherwise makes a
rolling deploy route traffic into a broken replica.

A29 adds the second dependency that answers the same question. An instance
holding an empty JWKS cannot verify any token, so it 401s every authenticated
caller while looking perfectly healthy; by this module's own rule that is not
ready either. The shape of the route is unchanged -- `{"status": ...}`, no
detail -- so the frozen contract still holds; only the circumstances that
produce 503 are wider.
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from api.contract import contract
from api.db import get_pool
from api.deps.current_user import ensure_jwks, jwks_ready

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
    if not jwks_ready():
        # Heal without a restart: the startup fetch is allowed to fail (a
        # transient fault at boot must not become a crash-loop), so the
        # readiness probe is what retries. `ensure_jwks` has its own retry
        # floor, so a probe every second does not become a fetch every second.
        await ensure_jwks()
        if not jwks_ready():
            # Same bare body as the database branch, for the same reason: a
            # readiness body is unauthenticated, so it names no dependency.
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "unavailable"}
    return {"status": "ready"}

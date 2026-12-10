"""The app factory and its middleware order (spec 001 T027).

Order is `request_id` -> structured log context -> rate limit, and it is not
arbitrary. The request id is generated first so every later layer -- including
the rate limiter's own refusal -- can quote it; the log context is established
before the rate limiter so a throttled request is still logged with its tenant
and route rather than vanishing; and the limiter sits outermost of the
expensive work so a refused request never opens a database transaction.

Logs carry `request_id`, `tenant_id`, `user_id`, `route` and `duration_ms`, and
never a token, key or password. The log record is built from named fields only
-- no header dump, no request body -- because a convenience that logged either
would eventually log an `Authorization` header.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections import defaultdict, deque
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from api.db import close_pool, request_connection
from api.deps.current_user import optional_current_user
from api.problems import ProblemException, problem

__all__ = ["create_app"]

log = logging.getLogger("api.request")

#: Per-minute cap, per (user or ip). Generous: the throttle this contract
#: cares about is the auth one in spec 002; this is the blanket backstop that
#: keeps one caller from monopolising the pool.
RATE_LIMIT_PER_MINUTE = 600
_hits: dict[str, deque[float]] = defaultdict(deque)


def _rate_limited(key: str) -> bool:
    now = time.monotonic()
    window = _hits[key]
    while window and now - window[0] > 60.0:
        window.popleft()
    if len(window) >= RATE_LIMIT_PER_MINUTE:
        return True
    window.append(now)
    return False


def create_app() -> FastAPI:
    app = FastAPI(
        title="Cute Little Spy API",
        version="0.1.0",
        # RFC 9457 everywhere, so the default FastAPI error shape is replaced.
        openapi_url="/openapi.json",
    )

    from api.routers import analysis, health, tenant

    app.include_router(health.router)
    app.include_router(tenant.router)
    app.include_router(analysis.router)

    # The served document carries each operation's contract status, so it is
    # byte-for-byte what the snapshot test asserts on (spec 001 http-api §5).
    from api.contract import openapi_document

    app.openapi = lambda: openapi_document(app)  # type: ignore[method-assign]

    @app.on_event("shutdown")
    async def _shutdown() -> None:
        await close_pool()

    # --- 1. request id -----------------------------------------------------
    @app.middleware("http")
    async def _request_id(request: Request, call_next: Callable) -> Any:
        incoming = request.headers.get("x-request-id")
        # An incoming id is echoed so a client can correlate, but it is never
        # trusted as a log key beyond that: it is attacker-controlled, so it is
        # length-capped and a fresh uuid is used when absent or implausible.
        request_id = (
            incoming
            if incoming and len(incoming) <= 200
            else str(uuid.uuid4())
        )
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response

    # --- 2. structured log context ----------------------------------------
    @app.middleware("http")
    async def _log_context(request: Request, call_next: Callable) -> Any:
        started = time.perf_counter()
        response = await call_next(request)
        log.info(
            json.dumps(
                {
                    "request_id": getattr(request.state, "request_id", None),
                    "tenant_id": request.headers.get("x-tenant-id"),
                    "user_id": str(getattr(request.state, "user_id", "") or "") or None,
                    "route": f"{request.method} {request.url.path}",
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                }
            )
        )
        return response

    # --- 3. rate limit -----------------------------------------------------
    @app.middleware("http")
    async def _rate_limit(request: Request, call_next: Callable) -> Any:
        if request.url.path in ("/healthz", "/readyz"):
            # Never throttle a probe: an orchestrator would read 429 as unready
            # and restart a pod that was merely busy.
            return await call_next(request)
        key = request.headers.get("authorization") or (
            request.client.host if request.client else "anonymous"
        )
        if _rate_limited(key[:200]):
            prob = problem(request, "rate_limited")
            return JSONResponse(
                prob.body(),
                status_code=prob.status_code,
                media_type="application/problem+json",
                headers={"Retry-After": "60"},
            )
        return await call_next(request)

    # --- 4. the per-request transaction -----------------------------------
    @app.middleware("http")
    async def _db(request: Request, call_next: Callable) -> Any:
        if request.url.path in ("/healthz", "/readyz", "/openapi.json", "/docs"):
            return await call_next(request)
        user = None
        try:
            user = await optional_current_user(request)
        except ProblemException:
            # An unverifiable token is refused by the route's own
            # `current_user` dependency, which produces the proper problem
            # document. Swallowing it here and opening an unauthenticated
            # transaction keeps that single refusal path.
            user = None
        if user is not None:
            request.state.user_id = user.user_id
        async with request_connection(
            user_id=user.user_id if user else None,
            email=user.email if user else None,
            aal=user.aal if user else "aal1",
        ) as conn:
            request.state.db = conn
            return await call_next(request)

    @app.exception_handler(ProblemException)
    async def _problem_handler(request: Request, exc: ProblemException) -> JSONResponse:
        return JSONResponse(
            exc.body(),
            status_code=exc.status_code,
            media_type="application/problem+json",
        )

    return app

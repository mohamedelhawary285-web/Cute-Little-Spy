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

import asyncpg
from fastapi.exceptions import RequestValidationError
from py_core.repositories.base import RecordNotFound

from api.db import close_pool, request_connection
from api.deps.current_user import ensure_jwks, optional_current_user
from api import picture_files
from api.problems import ProblemException, map_sqlstate, problem, reason_for_sqlstate
from api.security import security_events

__all__ = ["create_app"]

log = logging.getLogger("api.request")

#: Per-minute cap, per client address. Generous: the throttle this contract
#: cares about is the auth one in spec 002; this is the blanket backstop that
#: keeps one caller from monopolising the pool.
RATE_LIMIT_PER_MINUTE = 600

#: How many limiter keys are kept before the inactive ones are swept. The
#: addresses are unbounded -- a client controls its own source address -- so
#: the table has to be bounded or it is a memory-growth primitive.
RATE_LIMIT_MAX_KEYS = 10_000

_hits: dict[str, deque[float]] = defaultdict(deque)


def _rate_limited(key: str) -> bool:
    """Whether this key is over its quota for the rolling minute."""
    now = time.monotonic()
    window = _hits[key]
    while window and now - window[0] > 60.0:
        window.popleft()
    over = len(window) >= RATE_LIMIT_PER_MINUTE
    if not over:
        window.append(now)
    _sweep_hits(now)
    return over


def _sweep_hits(now: float) -> None:
    """Bound the limiter's memory.

    A key's window is pruned when THAT key returns, so without a sweep the
    table keeps an entry for every address ever seen, forever. The sweep
    runs only once the table has grown past its cap, so the hot path stays
    O(1) and the table never exceeds roughly twice the cap.
    """
    if len(_hits) <= RATE_LIMIT_MAX_KEYS:
        return
    stale = [
        key for key, window in _hits.items() if not window or now - window[-1] > 60.0
    ]
    for key in stale:
        _hits.pop(key, None)
    if len(_hits) > RATE_LIMIT_MAX_KEYS:
        oldest = sorted(_hits.items(), key=lambda item: item[1][-1] if item[1] else 0.0)
        for key, _ in oldest[: len(_hits) - RATE_LIMIT_MAX_KEYS]:
            _hits.pop(key, None)


class _RollBack(Exception):
    """Raised inside the request transaction to roll it back on a 4xx/5xx."""


#: The sign-in proxy's routes (spec 001 §2.2).
_AUTH_PREFIX = "/auth/"

#: The DML a method performs, for the context-sensitive SQLSTATE mappings.
_OPERATION = {"POST": "INSERT", "PUT": "UPDATE", "PATCH": "UPDATE", "DELETE": "DELETE"}


def _db_problem(request: Request, exc: asyncpg.PostgresError) -> JSONResponse:
    """spec 001 sql-interface §5: SQLSTATE -> slug; no database message ever
    reaches a body. Used by the exception handler and for errors raised at
    commit by deferred constraints."""
    sqlstate = getattr(exc, "sqlstate", "") or ""
    constraint = getattr(exc, "constraint_name", "") or ""
    operation = _OPERATION.get(request.method.upper(), "")
    slug = map_sqlstate(sqlstate, constraint, operation)
    if slug == "internal_error":
        log.error(
            "unmapped database error %s on %s %s (request_id=%s)",
            sqlstate,
            request.method,
            request.url.path,
            getattr(request.state, "request_id", None),
            exc_info=exc,
        )
    return _render(
        problem(
            request, slug, reason=reason_for_sqlstate(sqlstate, constraint, operation)
        )
    )


def _render(exc: ProblemException) -> JSONResponse:
    return JSONResponse(
        exc.body(),
        status_code=exc.status_code,
        media_type="application/problem+json",
        headers=exc.headers_out(),
    )


def create_app() -> FastAPI:
    app = FastAPI(
        title="Cute Little Spy API",
        version="0.1.0",
        # RFC 9457 everywhere, so the default FastAPI error shape is replaced.
        openapi_url="/openapi.json",
    )

    from api.routers import (
        analysis,
        assignments,
        audit,
        auth,
        branches,
        categories,
        companies,
        health,
        invitations,
        market_data,
        market_summary,
        me,
        members,
        pictures,
        products,
        records,
        regions,
        reviews,
        tenant,
    )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(me.router)
    app.include_router(tenant.router)
    app.include_router(members.router)
    app.include_router(regions.router)
    app.include_router(assignments.router)
    app.include_router(audit.router)
    app.include_router(invitations.router)
    app.include_router(analysis.router)
    # spec 005: the review lifecycle. BEFORE market_data/companies/records,
    # because its literal `/reviews/queue` path must win over the reviews
    # DIMENSION's parameterised `/reviews/{id}` item route below it -- the
    # two routers share the `/reviews` prefix by contract, and FastAPI
    # resolves a literal against a parameter in registration order.
    app.include_router(reviews.router)
    # Last of the four: its paths are concrete (/prices, /locations), so it
    # shadows nothing above it -- but order is the reason a literal
    # /{dimension} route was rejected, so the ordering stays deliberate.
    app.include_router(market_data.router)
    # spec 015: the category read surface. A concrete path, like the
    # dimensions above, so it shadows nothing.
    app.include_router(categories.router)
    # spec 015 US12: /product-prices and /products/{id}/price-history.
    app.include_router(products.router)
    # spec 015 US13: /branches, and /store-images/upload -- a literal POST path
    # beside the dimension's own `/store-images`.
    app.include_router(branches.router)
    app.include_router(pictures.router)
    # spec 015 US14: /market-summary and /price-changes.
    app.include_router(market_summary.router)
    # spec 004 writes, and the nine other dimensions' reads: concrete paths
    # too, one per dimension. /prices and /locations writes are registered
    # here while their GETs stay in market_data above -- one handler per
    # method and path.
    app.include_router(companies.router)
    app.include_router(records.router)

    # The served document carries each operation's contract status, so it is
    # byte-for-byte what the snapshot test asserts on (spec 001 http-api §5).
    from api.contract import openapi_document

    app.openapi = lambda: openapi_document(app)  # type: ignore[method-assign]

    @app.on_event("startup")
    async def _startup() -> None:
        # A29: the API had no startup JWKS source, so a deployed instance held
        # an empty key set and refused every caller. Failure here is logged,
        # not fatal -- `/readyz` reports the empty key set as unavailable and
        # the fetch is retried from there, so a transient fault at boot does
        # not become a crash-loop. With no `SUPABASE_URL` configured this is a
        # no-op, which is what keeps the test suite offline.
        await ensure_jwks()

    @app.on_event("shutdown")
    async def _shutdown() -> None:
        await security_events.drain()
        await close_pool()

    # --- the per-request transaction --------------------------------------
    #
    # REGISTERED FIRST, so it runs LAST. FastAPI runs the last-added
    # middleware first, so the registration order below is the REVERSE of the
    # execution order, and the numbering in the comments records the
    # execution order:
    #
    #     request id -> log context -> rate limit -> transaction
    #
    # The transaction is last so that a request the limiter rejects never
    # opens one: the rejection is answered from the limiter alone, with no
    # connection taken from the pool. The log context is outside the limiter
    # so that a throttled request is logged like any other, and the request
    # id is outside both so that every response carries one.
    @app.middleware("http")
    async def _db(request: Request, call_next: Callable) -> Any:
        if request.url.path in ("/healthz", "/readyz", "/openapi.json", "/docs"):
            return await call_next(request)
        if request.url.path.startswith(_AUTH_PREFIX):
            # The sign-in proxy opens NO request transaction: its throttle
            # counters run in short transactions of their own, and the
            # escalating delay must not hold a pooled connection (FR-021).
            response = await call_next(request)
            security_events.dispatch(request)
            return response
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
        # A refusal or an error must leave NOTHING behind. Exception handlers
        # turn a raised problem into a response INSIDE `call_next`, so the
        # context manager below would otherwise see a clean exit and commit
        # whatever the handler wrote before it refused. Any 4xx/5xx therefore
        # rolls the transaction back explicitly.
        response = None
        saved = False
        try:
            async with request_connection(
                user_id=user.user_id if user else None,
                email=user.email if user else None,
                aal=user.aal if user else "aal1",
            ) as conn:
                request.state.db = conn
                response = await call_next(request)
                if response.status_code >= 400:
                    raise _RollBack
            saved = True
        except _RollBack:
            pass
        except asyncpg.PostgresError as exc:
            # Raised at COMMIT, by a deferred constraint trigger, after the
            # handler had already chosen a 2xx: nothing was committed, so the
            # answer is the mapped problem, never the success it replaced.
            response = _db_problem(request, exc)
        finally:
            # Files follow their rows, so only once the rows are final.
            await picture_files.settle(request, saved=saved)
        # After the transaction has closed and the response is decided, never
        # before: FR-049.
        security_events.dispatch(request)
        return response

    # --- 3. rate limit -----------------------------------------------------
    @app.middleware("http")
    async def _rate_limit(request: Request, call_next: Callable) -> Any:
        if request.url.path in ("/healthz", "/readyz"):
            # Never throttle a probe: an orchestrator would read 429 as unready
            # and restart a pod that was merely busy.
            return await call_next(request)
        # The client ADDRESS, never the Authorization header. The header is
        # unverified at this point -- nothing has checked it against the
        # issuer -- so keying on it hands out a fresh quota for every new
        # token value, and the limiter stops limiting anything.
        key = request.client.host if request.client else "anonymous"
        if _rate_limited(key[:200]):
            prob = problem(request, "rate_limited")
            return JSONResponse(
                prob.body(),
                status_code=prob.status_code,
                media_type="application/problem+json",
                headers={"Retry-After": "60", **prob.headers_out()},
            )
        return await call_next(request)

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
                    # Said explicitly, not left out by omission: these bodies
                    # carry a password or an address (spec 001 T056).
                    **(
                        {"body": "excluded"}
                        if request.url.path.startswith(_AUTH_PREFIX)
                        else {}
                    ),
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                }
            )
        )
        return response

    # --- 1. request id -----------------------------------------------------
    #
    # REGISTERED LAST, so it runs FIRST: every response carries an id, and
    # every log line and every rejection is correlated with it.
    @app.middleware("http")
    async def _request_id(request: Request, call_next: Callable) -> Any:
        incoming = request.headers.get("x-request-id")
        # An incoming id is echoed so a client can correlate, but it is never
        # trusted as a log key beyond that: it is attacker-controlled, so it is
        # length-capped and a fresh uuid is used when absent or implausible.
        request_id = (
            incoming if incoming and len(incoming) <= 200 else str(uuid.uuid4())
        )
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response

    @app.exception_handler(ProblemException)
    async def _problem_handler(request: Request, exc: ProblemException) -> JSONResponse:
        return _render(exc)

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # `validation_failed` with `errors[]` (http-api §4), naming the field
        # and the rule and NEVER echoing the input: FastAPI's default body
        # carries `input`, which on /auth/* would be the password.
        errors = [
            {
                "field": ".".join(str(p) for p in err.get("loc", ())[1:]) or None,
                "code": err.get("type"),
            }
            for err in exc.errors()
        ]
        return _render(problem(request, "validation_failed", errors=errors))

    @app.exception_handler(RecordNotFound)
    async def _not_found_handler(request: Request, exc: RecordNotFound) -> JSONResponse:
        # The one refusal path for an identifier (T044): one body whatever the
        # cause. Whether it was a cross-tenant probe is decided after the
        # response, by the database (FR-003a, FR-046a).
        security_events.note_probe(
            request,
            acting_tenant=exc.tenant_id,
            table=exc.table,
            entity_id=exc.entity_id,
            write=exc.write,
        )
        return _render(problem(request, "not_found"))

    @app.exception_handler(asyncpg.PostgresError)
    async def _db_error_handler(
        request: Request, exc: asyncpg.PostgresError
    ) -> JSONResponse:
        return _db_problem(request, exc)

    return app

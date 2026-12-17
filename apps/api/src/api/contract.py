"""Route contract tagging (spec 001 T032).

Every route carries `x-contract-status`, and the `stable` set must equal
`contracts/stable.txt`. The point is that promoting a route to `stable` becomes
a deliberate, reviewable edit to a checked-in file rather than a decorator
argument someone changes in passing -- and the constitution permits `stable`
only once a route's tables and RLS exist.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Callable, Literal

from fastapi import FastAPI
from fastapi.routing import APIRoute

from api.problems import PROBLEMS

__all__ = [
    "CONTRACTS_DIR",
    "contract",
    "is_implemented",
    "iter_api_routes",
    "openapi_document",
    "read_list",
    "stable_routes",
]

Status = Literal["stable", "draft"]

#: Checked in at the repo root, not under apps/api: the lists describe the
#: published contract, which the generated client and the frontend also read.
CONTRACTS_DIR = Path(__file__).resolve().parents[4] / "contracts"


def contract(status: Status, *, implemented: bool = True) -> Callable:
    """Tag an operation. Applied to the route function, read at app build.

    `implemented=False` declares a route whose request and response shapes are
    frozen and published but whose behaviour belongs to a later spec -- it
    answers `501` (`api.problems.not_implemented`) and stays listed in
    `contracts/not_implemented.txt`. spec 001 T059's invitations are the case:
    "declared `stable` with their final request and response shapes, returning
    501 and listed in `contracts/not_implemented.txt`". Without the marker the
    contract test would count the declared route as implemented and refuse the
    listing.
    """
    if status not in ("stable", "draft"):
        raise ValueError(f"contract status must be 'stable' or 'draft', got {status!r}")

    def _decorate(func: Callable) -> Callable:
        func.__contract_status__ = status  # type: ignore[attr-defined]
        func.__contract_implemented__ = implemented  # type: ignore[attr-defined]
        return func

    return _decorate


def is_implemented(route: Any) -> bool:
    """False only for a route declared with `contract(..., implemented=False)`."""
    return getattr(route.endpoint, "__contract_implemented__", True)


def read_list(name: str) -> set[str]:
    """Read one of the contract lists; absent file means an empty set.

    Absent rather than an error so a fresh checkout starts with nothing stable,
    which is the safe direction: a missing list cannot accidentally promote a
    route.
    """
    path = CONTRACTS_DIR / name
    if not path.exists():
        return set()
    return {
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }


def iter_api_routes(app: Any):
    """Yield every APIRoute, descending into included routers.

    Recent FastAPI versions wrap `include_router` mounts in `_IncludedRouter`
    objects; the real APIRoutes hang off the wrapped router's `.routes`,
    reachable through the mount's `original_router`. Iterating the app's
    top-level table alone sees none of them (the tagging machinery would
    quietly tag nothing, and every route would look untagged).
    """
    stack: list[Any] = list(app.routes)
    seen: set[int] = set()
    while stack:
        route = stack.pop()
        if isinstance(route, APIRoute):
            yield route
            continue
        obj_id = id(route)
        if obj_id in seen:
            continue
        seen.add(obj_id)
        nested = getattr(route, "original_router", None) or getattr(
            route, "router", None
        )
        if nested is not None and hasattr(nested, "routes"):
            stack.extend(nested.routes)


def stable_routes(app: Any) -> set[str]:
    """`METHOD /path` for every route tagged stable."""
    out: set[str] = set()
    for route in iter_api_routes(app):
        status = getattr(route.endpoint, "__contract_status__", None)
        if status == "stable":
            for method in sorted(getattr(route, "methods", []) or []):
                if method not in ("HEAD", "OPTIONS"):
                    out.add(f"{method} {route.path}")
    return out


def openapi_document(app: Any) -> dict[str, Any]:
    """The generated OpenAPI document with each operation's contract status.

    `x-contract-status` is part of the published contract (spec 001 http-api
    §5: every route carries it), so the document served at `/openapi.json` and
    the snapshot checked in at `contracts/openapi.foundation.json` both carry
    it -- the client generator and the frontend read the same file the
    contract tests assert on, not a second, diverging shape.

    Calls `FastAPI.openapi` unbound: `create_app` overrides the instance
    method with this function, so `app.openapi()` here would recurse forever.
    """
    # A COPY: FastAPI caches the generated schema on the app and returns that
    # same dict on every call, and the post-processing below consumes the
    # routes' `x-` markers. Editing the cache in place made the second
    # `/openapi.json` lose what the first published (review finding).
    doc = copy.deepcopy(FastAPI.openapi(app))
    statuses: dict[tuple[str, str], str] = {}
    for route in iter_api_routes(app):
        status = getattr(route.endpoint, "__contract_status__", None)
        if status:
            for method in getattr(route, "methods", []):
                if method in ("GET", "POST", "PATCH", "PUT", "DELETE"):
                    statuses[(route.path, method)] = status
    for path, operations in (doc.get("paths") or {}).items():
        for method, operation in operations.items():
            status = statuses.get((path, method.upper()))
            if status:
                operation["x-contract-status"] = status
    _publish_validation_problem(doc)
    _publish_route_rules(doc)
    return doc


#: Any problem body other than `validation_failed` (spec 001 http-api §4).
_ANY_PROBLEM: dict[str, Any] = {
    "title": "Problem",
    "type": "object",
    "required": ["type", "title", "status", "instance"],
    "properties": {
        "type": {"type": "string"},
        "title": {"type": "string"},
        "status": {"type": "integer"},
        "detail": {"type": "string"},
        "instance": {"type": "string"},
    },
}


def _problem_schema(slugs: list[str]) -> dict[str, Any]:
    return {
        "allOf": [
            {"$ref": "#/components/schemas/Problem"},
            {"properties": {"type": {"enum": [f"/problems/{s}" for s in slugs]}}},
        ]
    }


def _publish_route_rules(doc: dict[str, Any]) -> None:
    """Publish what a route enforces but its signature cannot declare.

    * `X-Tenant-Id` is REQUIRED wherever it appears. The dependency declares
      it optional only so a missing header is `tenant_header_missing` (400),
      not FastAPI's 422; the contract requires it on every such operation.
    * `x-required-headers` (set by a route's `openapi_extra`): headers the
      route refuses without, for the same reason declared optional in code.
    * `x-problems`: further problems by status -- a 409 is added; a 422 becomes
      `oneOf` the validation problem and these.
    The `x-` keys are consumed here and never published.
    """
    schemas = doc.setdefault("components", {}).setdefault("schemas", {})
    for operations in (doc.get("paths") or {}).values():
        for operation in operations.values():
            if not isinstance(operation, dict):
                continue
            required = set(operation.pop("x-required-headers", []))
            for parameter in operation.get("parameters", []):
                if parameter.get("in") == "header" and (
                    parameter["name"] == "X-Tenant-Id" or parameter["name"] in required
                ):
                    parameter["required"] = True
                    # Required means a value, not a null: drop the `null`
                    # branch the optional-in-code declaration carries.
                    schema = parameter.get("schema", {})
                    branches = [
                        b for b in schema.get("anyOf", []) if b.get("type") != "null"
                    ]
                    if len(branches) == 1:
                        parameter["schema"] = {
                            **{k: v for k, v in schema.items() if k != "anyOf"},
                            **branches[0],
                        }
            problems = operation.pop("x-problems", None)
            if not problems:
                continue
            schemas["Problem"] = _ANY_PROBLEM
            responses = operation.setdefault("responses", {})
            for status, slugs in sorted(problems.items()):
                described = _problem_schema(slugs)
                if status == "422":
                    # The unified 422 already admits every 422 slug of the
                    # catalogue (see _publish_validation_problem); overwriting
                    # it with a route-local oneOf would re-narrow it to a set
                    # the route does not actually honour.
                    continue
                responses[status] = {
                    "description": ", ".join(slugs)
                    if status != "422"
                    else "Validation failed, or " + ", ".join(slugs),
                    "content": {"application/problem+json": {"schema": described}},
                }


#: The `validation_failed` problem the API actually returns (http-api §4), in
#: place of FastAPI's default `HTTPValidationError`, which no response carries:
#: the app's `RequestValidationError` handler renders this shape instead.
_PROBLEM_SCHEMA: dict[str, Any] = {
    "title": "ValidationProblem",
    "type": "object",
    "required": ["type", "title", "status", "instance", "errors"],
    "properties": {
        "type": {"type": "string", "const": "/problems/validation_failed"},
        "title": {"type": "string"},
        "status": {"type": "integer", "const": 422},
        "detail": {"type": "string"},
        "instance": {"type": "string"},
        "errors": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["field", "code"],
                "properties": {
                    "field": {"type": ["string", "null"]},
                    "code": {"type": ["string", "null"]},
                },
            },
        },
    },
}


#: Every catalogue slug whose status is 422 except `validation_failed`, which
#: has its own richer schema. A 422 is one of these or the validation problem.
_422_PROBLEM_SLUGS: list[str] = sorted(
    slug
    for slug, status in PROBLEMS.items()
    if status == 422 and slug != "validation_failed"
)


def _publish_validation_problem(doc: dict[str, Any]) -> None:
    """Every operation that validates input declares the 422 it really sends.

    The body is `oneOf` the validation problem (field-level `errors`) or any
    other 422 slug of the catalogue. The second branch is what was missing:
    a route answering `cross_tenant_reference`, `analysis_period_invalid` or
    `expected_base_currency_required` with 422 published only the validation
    shape, so a schema-checking client (Schemathesis) rightly called it a
    violation. The branches cannot both match: `validation_failed` is
    excluded from the problem branch, and the validation branch requires
    `errors`.
    """
    schemas = doc.setdefault("components", {}).setdefault("schemas", {})
    schemas.pop("HTTPValidationError", None)
    schemas.pop("ValidationError", None)
    schemas["ValidationProblem"] = _PROBLEM_SCHEMA
    schemas["Problem"] = _ANY_PROBLEM
    response = {
        "description": "Validation failed, or a named 422 problem",
        "content": {
            "application/problem+json": {
                "schema": {
                    "oneOf": [
                        {"$ref": "#/components/schemas/ValidationProblem"},
                        _problem_schema(_422_PROBLEM_SLUGS),
                    ]
                }
            }
        },
    }
    for operations in (doc.get("paths") or {}).values():
        for operation in operations.values():
            if not isinstance(operation, dict):
                continue
            takes_input = operation.get("requestBody") or operation.get("parameters")
            responses = operation.setdefault("responses", {})
            if "422" in responses or takes_input:
                responses["422"] = response

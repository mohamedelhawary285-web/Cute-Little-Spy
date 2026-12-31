"""Reading a PATCH body into a model, refusing with `validation_failed` (spec 001).

Why the body is read by hand rather than declared as a FastAPI parameter: a
declared body that fails validation raises FastAPI's `RequestValidationError`,
whose default answer is `{"detail": [...]}` -- not the RFC 9457 document the
frozen catalogue promises (`validation_failed` 422 with `errors[]`, contract
§4). Reading the body here keeps every refusal on the one problem path. The
request schema is still published: each route passes `openapi_body(Model)` as
its `openapi_extra`, so the OpenAPI document carries the same model.

An `errors[]` entry is `{"field": <name>, "code": <code>}` and never quotes the
submitted value back -- a body is caller-controlled, and echoing it into a
problem document is how a value meant for one log ends up in another.
"""

from __future__ import annotations

import json
from typing import Any, TypeVar

from fastapi import Request
from pydantic import BaseModel, ValidationError

from api.problems import problem

__all__ = ["MAX_PATCH_BYTES", "openapi_body", "read_patch"]

#: A settings PATCH is a handful of short fields. Anything near this is not one.
MAX_PATCH_BYTES = 16 * 1024

M = TypeVar("M", bound=BaseModel)


def openapi_body(model: type[BaseModel], *, required: bool = True) -> dict[str, Any]:
    """`openapi_extra` publishing `model` as the operation's JSON request body.

    `required=False` (spec 005's reviewable-dimension DELETE): the body is
    optional, so a bodyless request is conformant and the generated
    client's body argument is optional -- the route still demands the
    reason at runtime when the target row is `approved`.
    """
    return {
        "requestBody": {
            "required": required,
            "content": {"application/json": {"schema": model.model_json_schema()}},
        }
    }


def _code(error: dict[str, Any]) -> str:
    kind = error.get("type", "")
    if kind == "extra_forbidden":
        return "unknown_field"
    if kind == "missing":
        return "required"
    return "invalid"


async def _bounded_body(request: Request, limit: int = MAX_PATCH_BYTES) -> bytes:
    """The body, refused as `payload_too_large` the moment it passes the cap.

    Checked while the chunks arrive -- and up front from `Content-Length` --
    rather than after `request.body()` has buffered all of it, so an oversized
    body never sits in memory whole.
    """
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise problem(request, "payload_too_large")
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise problem(request, "payload_too_large")
        chunks.append(chunk)
    return b"".join(chunks)


async def read_patch(
    request: Request,
    model: type[M],
    *,
    read_only: frozenset[str] = frozenset(),
    allow_empty: bool = False,
) -> M:
    """Parse the body as a JSON object and validate it against `model`.

    A key in `read_only` is refused with code `read_only` -- never silently
    ignored, because a client that believes it changed a field it cannot change
    has been told something false. Every refusal is collected before raising,
    so one response names every bad field.

    `allow_empty` (spec 005's DELETE body) treats a body-LESS request as
    every field absent rather than `invalid_body`: the body is optional,
    and an absent one is not malformed.
    """
    raw = await _bounded_body(request)
    if allow_empty and not raw:
        return model()
    try:
        data = json.loads(raw) if raw else None
    except (ValueError, UnicodeDecodeError):
        data = None
    if not isinstance(data, dict):
        raise problem(
            request, "validation_failed", errors=[{"field": "", "code": "invalid_body"}]
        )

    errors: list[dict[str, Any]] = [
        {"field": key, "code": "read_only"} for key in sorted(data) if key in read_only
    ]
    candidate = {k: v for k, v in data.items() if k not in read_only}
    try:
        parsed = model.model_validate(candidate)
    except ValidationError as exc:
        for err in exc.errors():
            loc = err.get("loc") or ()
            field = str(loc[0]) if loc else ""
            errors.append({"field": field, "code": _code(err)})
        parsed = None
    if errors:
        raise problem(request, "validation_failed", errors=errors)
    assert parsed is not None
    return parsed

"""`POST /store-images/upload` -- one picture of a branch or a product
(spec 015 T111, US13, FR-069, FR-070, contracts/http-api.md §3).

The order is the point: role, size, fields, content, row, file. The row is
created before the file is stored, inside the request's transaction, so a row
that is refused never had a file, and a file that cannot be stored takes the
row with it. `picture_files` explains the rest.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import asyncpg
import httpx
from fastapi import APIRouter, Request
from py_core.domain.market_data import DIMENSIONS
from py_core.services.market_data_service import MarketDataService
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from api import picture_files
from api.contract import contract
from api.deps.require_role import FieldWriter
from api.deps.require_scope import refuse_out_of_scope
from api.problems import problem
from api.schemas.branches import PictureFields
from api.schemas.market_data import MODELS, out
from api.schemas.patch_body import _code

router = APIRouter(tags=["market-data"])

_PICTURES = DIMENSIONS["store-images"]

#: Room for the text fields and the multipart framing around a full-size file.
_MAX_BODY = picture_files.MAX_BYTES + 64 * 1024
#: Past the limit the rest is read and dropped, so the sender hears "too large"
#: and not a broken connection -- up to here, where reading stops.
_MAX_DRAIN = 4 * picture_files.MAX_BYTES

_FORM_SCHEMA = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file", "alt_text"],
                    "additionalProperties": False,
                    "description": "Exactly one of `location_id` and `product_id`.",
                    "properties": {
                        "file": {
                            "type": "string",
                            "format": "binary",
                            "description": "JPEG, PNG or WebP, at most 10 MB.",
                        },
                        "alt_text": {
                            "type": "string",
                            "minLength": 1,
                            "maxLength": 300,
                            "description": "What the picture shows.",
                        },
                        "taken_on": {
                            "type": "string",
                            "format": "date",
                            "description": "Not in the future.",
                        },
                        "location_id": {"type": "string", "format": "uuid"},
                        "product_id": {"type": "string", "format": "uuid"},
                    },
                }
            }
        },
    },
    "x-problems": {
        "403": ["out_of_scope"],
        "413": ["picture_too_large"],
        "415": ["picture_type_unsupported"],
        "422": ["picture_subject_required", "cross_tenant_reference"],
    },
}


async def _received(request: Request) -> list[bytes]:
    """The request's body, never holding more than one full-size upload."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > _MAX_DRAIN:
        raise problem(request, "picture_too_large")
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size <= _MAX_BODY:
            chunks.append(chunk)
        elif size > _MAX_DRAIN:
            break
        else:
            chunks.clear()
    if size > _MAX_BODY:
        raise problem(request, "picture_too_large")
    return chunks


async def _read_form(request: Request) -> tuple[bytes, dict[str, Any]]:
    """The file's bytes and the text fields."""
    chunks = await _received(request)

    async def body() -> AsyncIterator[bytes]:
        for chunk in chunks:
            yield chunk

    def refuse(field: str, code: str) -> Exception:
        return problem(
            request, "validation_failed", errors=[{"field": field, "code": code}]
        )

    kind = request.headers.get("content-type", "")
    if not kind.lower().startswith("multipart/form-data"):
        raise refuse("", "invalid_body")
    try:
        form = await MultiPartParser(
            request.headers, body(), max_files=1, max_fields=8
        ).parse()
    except (MultiPartException, KeyError, ValueError):
        raise refuse("", "invalid_body") from None
    try:
        fields = dict(form)
        file = fields.pop("file", None)
        if not isinstance(file, UploadFile):
            raise refuse("file", "required")
        if any(isinstance(v, UploadFile) for v in fields.values()):
            raise refuse("", "invalid_body")
        data = await file.read()
    finally:
        await form.close()
    if len(data) > picture_files.MAX_BYTES:
        raise problem(request, "picture_too_large")
    return data, fields


@router.post(
    "/store-images/upload",
    status_code=201,
    summary="Add a picture to a branch or a product (always draft)",
    response_model=MODELS["store-images"].out,
    openapi_extra=_FORM_SCHEMA,
)
@contract("stable")
async def upload_picture(request: Request, tenant: FieldWriter) -> dict[str, Any]:
    """Checked by content, stripped of EXIF data including GPS, then stored."""
    data, raw = await _read_form(request)
    try:
        fields = PictureFields.model_validate(raw)
    except ValidationError as exc:
        raise problem(
            request,
            "validation_failed",
            errors=[
                {"field": str(e["loc"][0]) if e["loc"] else "", "code": _code(dict(e))}
                for e in exc.errors()
            ],
        ) from None
    if (fields.location_id is None) == (fields.product_id is None):
        raise problem(request, "picture_subject_required")
    try:
        clean = await asyncio.to_thread(picture_files.clean_picture, data)
    except picture_files.PictureRefused as refused:
        raise problem(request, refused.slug) from None

    conn = request.state.db
    try:
        made = await conn.fetchrow(
            "select id, storage_path"
            " from app.add_stored_picture($1, $2, $3, $4, $5, $6)",
            tenant.tenant_id,
            fields.location_id,
            fields.product_id,
            clean.extension,
            fields.alt_text,
            fields.taken_on,
        )
    except asyncpg.PostgresError as exc:
        if exc.sqlstate != "P0028":
            raise
        raise refuse_out_of_scope(request, tenant) from None
    try:
        await picture_files.store(request, made["storage_path"], clean)
    except (httpx.HTTPError, RuntimeError) as exc:
        picture_files.log.error("could not store a picture: %s", type(exc).__name__)
        raise problem(request, "internal_error") from None

    row = await MarketDataService(conn, tenant.tenant_id).get(_PICTURES, made["id"])
    body = out(_PICTURES, row)
    await picture_files.sign([body])
    return body

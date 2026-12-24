"""The files of product and branch pictures (spec 015 T111, D70, FR-070).

Three jobs, and only for the private bucket `market-images`. Field-operation
photos (`field-photos`) keep their GPS and never pass through here.

**Cleaning.** `clean_picture` decides by content, never by name or declared
type, and stores a picture it wrote itself: the pixels are decoded and encoded
again, so EXIF, GPS, XMP, comments and anything appended to the file have no
way through. Only three decoders are enabled.

**Storing.** The API is the only writer. It uses the server key, which passes
every storage policy, so each route checks the caller first: a file is written
only for a row the caller was allowed to create, and an address is signed only
for a row the caller could read. The key stays in the environment and is never
logged.

**Keeping files and rows together.** A row is created inside the request's
transaction and a file is not, so files are settled after it ends (`settle`):
removed with their row once that is final, and removed when the row they were
stored for was rolled back. A removal that fails is logged and the file stays,
readable by nobody, because reading needs the row.
"""

from __future__ import annotations

import io
import logging
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
from fastapi import Request
from PIL import Image, ImageOps

__all__ = [
    "MAX_BYTES",
    "Clean",
    "PictureRefused",
    "clean_picture",
    "note_removed",
    "settle",
    "sign",
    "store",
]

log = logging.getLogger("api.pictures")

BUCKET = "market-images"
#: The bucket's own limit (migration 0065), for the upload and what is stored.
MAX_BYTES = 10 * 1024 * 1024
#: Decoding needs about 4 bytes per pixel. A 48-megapixel phone photo passes.
MAX_PIXELS = 50_000_000
#: The longest side stored. Wider than any screen; keeps the result under the
#: size limit whatever the original's compression was.
MAX_EDGE = 4096
#: How long a signed address opens a picture (contracts/http-api.md §3).
ADDRESS_SECONDS = 600

#: Pillow format -> (extension, MIME type, save options).
_FORMATS: dict[str, tuple[str, str, dict[str, Any]]] = {
    "JPEG": ("jpg", "image/jpeg", {"quality": 90, "optimize": True}),
    "PNG": ("png", "image/png", {"optimize": True}),
    "WEBP": ("webp", "image/webp", {"quality": 90}),
}


class PictureRefused(Exception):
    """The file is not one we store; `slug` is the problem to answer."""

    def __init__(self, slug: str) -> None:
        super().__init__(slug)
        self.slug = slug


@dataclass(frozen=True)
class Clean:
    data: bytes
    extension: str
    mime: str


def _decoded(raw: bytes) -> tuple[Image.Image, str, bytes | None]:
    """The pixels, set upright, with the format and the colour profile."""
    try:
        with Image.open(io.BytesIO(raw), formats=tuple(_FORMATS)) as img:
            if img.width * img.height > MAX_PIXELS:
                raise PictureRefused("picture_too_large")
            # A phone JPEG with a second image inside opens as "MPO".
            fmt = "JPEG" if img.format == "MPO" else str(img.format)
            colours = (
                img.info.get("icc_profile") if img.mode in ("RGB", "RGBA") else None
            )
            see_through = "transparency" in img.info or img.mode in ("RGBA", "LA", "PA")
            upright = ImageOps.exif_transpose(img)
            pixels = upright.convert("RGBA" if see_through and fmt != "JPEG" else "RGB")
    except PictureRefused:
        raise
    except Image.DecompressionBombError:
        raise PictureRefused("picture_too_large") from None
    except Exception:
        # Decoders raise many types on a damaged or hostile file; all of them
        # mean the same thing here.
        raise PictureRefused("picture_type_unsupported") from None
    return pixels, fmt, colours


def clean_picture(raw: bytes) -> Clean:
    """`raw` decoded, set upright and written again without its metadata.

    CPU-bound: call it in a thread.
    """
    pixels, fmt, colours = _decoded(raw)
    pixels.thumbnail((MAX_EDGE, MAX_EDGE))
    # `info` is where Pillow carries metadata from one file to the next.
    pixels.info = {}
    extension, mime, options = _FORMATS[fmt]
    out = io.BytesIO()
    pixels.save(out, fmt, **options, **({"icc_profile": colours} if colours else {}))
    if out.tell() > MAX_BYTES:
        raise PictureRefused("picture_too_large")
    return Clean(out.getvalue(), extension, mime)


# ---------------------------------------------------------------------------
# The storage service
# ---------------------------------------------------------------------------


def _client() -> httpx.AsyncClient:
    base = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not base or not key:
        raise RuntimeError(
            "picture storage is not configured"
            " (SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY)"
        )
    return httpx.AsyncClient(
        base_url=f"{base}/storage/v1",
        headers={"Authorization": f"Bearer {key}", "apikey": key},
        timeout=30.0,
    )


async def store(request: Request, path: str, picture: Clean) -> None:
    """Store the file of a row this request created."""
    # Noted first: a store that fails half way may have left the file behind.
    _noted(request, "stored").append(path)
    async with _client() as http:
        answer = await http.post(
            f"/object/{BUCKET}/{path}",
            content=picture.data,
            headers={"Content-Type": picture.mime, "x-upsert": "false"},
        )
        answer.raise_for_status()


async def sign(bodies: Iterable[dict[str, Any]]) -> None:
    """Replace each `src` -- a stored path, or null -- with an address that
    opens the file for ten minutes. The caller has already read these rows
    under its own row level security.

    When the storage service is unavailable `src` becomes null: the rest of the
    record is still worth showing.
    """
    waiting = [b for b in bodies if b["src"] is not None]
    if not waiting:
        return
    signed: dict[str, str] = {}
    try:
        async with _client() as http:
            answer = await http.post(
                f"/object/sign/{BUCKET}",
                json={
                    "expiresIn": ADDRESS_SECONDS,
                    "paths": [b["src"] for b in waiting],
                },
            )
            answer.raise_for_status()
            base = str(http.base_url).rstrip("/")
            signed = {
                row["path"]: base + row["signedURL"]
                for row in answer.json()
                if row.get("signedURL")
            }
    except (httpx.HTTPError, RuntimeError, ValueError, KeyError) as exc:
        log.error("could not sign %d picture(s): %s", len(waiting), type(exc).__name__)
    for body in waiting:
        body["src"] = signed.get(body["src"])


# ---------------------------------------------------------------------------
# Files follow their rows
# ---------------------------------------------------------------------------

#: What a delete takes with it, by the slug of the deleted record. A company
#: takes its branches; its products must be gone already (`company_in_use`).
_PICTURES_OF: Mapping[str, str] = {
    "store-images": "s.id = $2",
    "products": "s.product_id = $2",
    "locations": "s.location_id = $2",
    "companies": "s.location_id in (select l.id from public.locations l"
    " where l.tenant_id = $1 and l.company_id = $2)",
}


def _noted(request: Request, kind: str) -> list[str]:
    notes = getattr(request.state, "picture_files", None)
    if notes is None:
        notes = request.state.picture_files = {"stored": [], "removed": []}
    return notes[kind]


async def note_removed(
    request: Request, tenant_id: UUID, slug: str, record_id: UUID
) -> None:
    """Remember the files that go when this record is deleted. Call it before
    the delete, while the rows still say which they are."""
    which = _PICTURES_OF.get(slug)
    if which is None:
        return
    rows = await request.state.db.fetch(
        "select s.storage_path from public.store_images s"
        f" where s.tenant_id = $1 and s.storage_path is not null and {which}",
        tenant_id,
        record_id,
    )
    _noted(request, "removed").extend(r["storage_path"] for r in rows)


async def settle(request: Request, *, saved: bool) -> None:
    """Once the transaction has ended: remove the files whose rows are gone."""
    if getattr(request.state, "picture_files", None) is None:
        return
    paths = _noted(request, "removed" if saved else "stored")
    if not paths:
        return
    try:
        async with _client() as http:
            for start in range(0, len(paths), 500):
                answer = await http.request(
                    "DELETE",
                    f"/object/{BUCKET}",
                    json={"prefixes": paths[start : start + 500]},
                )
                answer.raise_for_status()
    except (httpx.HTTPError, RuntimeError) as exc:
        log.error(
            "%d picture file(s) left behind without a row: %s",
            len(paths),
            type(exc).__name__,
        )

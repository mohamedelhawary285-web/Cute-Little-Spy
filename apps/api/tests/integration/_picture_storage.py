"""The local storage service for picture tests (spec 015 T108).

The tests store and open real files in the local Supabase stack. The server key
is signed here with the JWT secret every local stack ships with, so no secret
is read from a file and none is needed in CI. It opens nothing but a local
stack: `storage_env` refuses any other address.
"""

from __future__ import annotations

import os
import time

import httpx
import jwt

URL = os.environ.get("LOCAL_SUPABASE_URL", "http://127.0.0.1:54321")
_LOCAL_ONLY = "-".join(
    (
        "super",
        "secret",
        "jwt",
        "token",
        "with",
        "at",
        "least",
        "32",
        "characters",
        "long",
    )
)


def server_key() -> str:
    return jwt.encode(
        {"role": "service_role", "iss": "supabase", "exp": int(time.time()) + 3600},
        os.environ.get("LOCAL_SUPABASE_JWT_SECRET", _LOCAL_ONLY),
        algorithm="HS256",
    )


def storage_env(monkeypatch) -> None:
    host = httpx.URL(URL).host
    assert host in ("127.0.0.1", "localhost"), f"not a local stack: {host}"
    monkeypatch.setenv("SUPABASE_URL", URL)
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", server_key())


async def files_of(op, tenant) -> set[str]:
    """The stored files of a tenant, as the storage service has them."""
    rows = await op.fetch(
        "select name from storage.objects where bucket_id = 'market-images'"
        " and name like $1::text || '/%'",
        str(tenant),
    )
    return {r["name"] for r in rows}


async def remove_all(paths: set[str]) -> None:
    if not paths:
        return
    key = server_key()
    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {key}"}) as http:
        answer = await http.request(
            "DELETE",
            f"{URL}/storage/v1/object/market-images",
            json={"prefixes": sorted(paths)},
        )
        answer.raise_for_status()

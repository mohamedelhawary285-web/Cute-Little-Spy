"""Live E2E API launcher: serves the real app with a JWKS the harness can trust.

Why this exists rather than `uvicorn api.main:app`
--------------------------------------------------
The app as shipped cannot authenticate a real caller. `create_app()` never
installs a JWKS, and `api.deps.current_user._load_jwks` only ever reads a cache
that the pytest fixtures populate (see `apps/api/tests/conftest.py::jwks`), so a
normally-started server answers 401 to every token -- valid or not. On the other
side, local Supabase can only sign HS256 (`supabase/config.toml`: asymmetric JWT
signing keys are hosted-only) while the API accepts RS256 only, so no token the
local stack issues would be accepted even if one were installed.

The harness therefore mints its own RS256 key pair, installs the public half
into the running process, and signs one short-lived access token for a seeded
user. Nothing here is a product feature: it is the test rig for the identity
seam the product still needs (a startup JWKS source), and it lives outside the
app package so the app's own modules stay untouched.

It also resolves the rows a live run must not hard-code. `db reset` regenerates
every generated id, so the tenant, the analyst and the two competitors are read
from the database at start-up and handed to the Node side through
`handoff.json`, which Playwright then receives as `E2E_*` variables.

Environment
-----------
SUPABASE_DB_URL    superuser DSN for fixture lookups (default: local Postgres).
                   The API itself connects as `api_user` via SUPABASE_API_DB_URL,
                   exactly as in a real run, so RLS stays in the path.
LIVE_API_HOST      bind host (default 127.0.0.1)
LIVE_API_PORT      bind port (default 8000)
LIVE_HANDOFF_PATH  where to write the handoff document
LIVE_TENANT_SLUG   tenant to run as (default `acme`)
LIVE_USER_EMAIL    seeded user the token is minted for (default analyst@acme)
LIVE_COMPETITORS   comma-separated company names (default Competitor A,B)
LIVE_TOKEN_TTL     token lifetime in seconds (default 3600)
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


def handoff_path() -> Path:
    configured = os.environ.get("LIVE_HANDOFF_PATH", "").strip()
    if configured:
        return Path(configured)
    return Path(tempfile.gettempdir()) / "cute-little-spy-live" / "handoff.json"


async def resolve_fixtures(
    db_url: str, slug: str, email: str, competitors: list[str]
) -> dict:
    """Read the ids a live run needs. Fails loudly: a silent fallback would
    point the suite at another tenant and the assertions would still pass."""
    import asyncpg

    conn = await asyncpg.connect(db_url)
    try:
        tenant_id = await conn.fetchval(
            "select id from public.tenants where slug = $1", slug
        )
        if tenant_id is None:
            raise SystemExit(
                f"live api: no tenant with slug {slug!r} (has `db reset` run?)"
            )

        user_id = await conn.fetchval(
            "select id from auth.users where email = $1", email
        )
        if user_id is None:
            raise SystemExit(f"live api: no auth user {email!r} (has `db reset` run?)")

        rows = await conn.fetch(
            """
            select name, id
              from public.companies
             where tenant_id = $1
               and name = any($2::text[])
            """,
            tenant_id,
            competitors,
        )
        found = {row["name"]: str(row["id"]) for row in rows}
        missing = [name for name in competitors if name not in found]
        if missing:
            raise SystemExit(
                f"live api: tenant {slug!r} has no companies named {missing} (seed drift?)"
            )

        return {
            "tenant_id": str(tenant_id),
            "user_id": str(user_id),
            "user_email": email,
            "competitors": [{"name": name, "id": found[name]} for name in competitors],
        }
    finally:
        await conn.close()


def mint(fixtures: dict, ttl_seconds: int) -> dict:
    """Install the public key on the running app and sign one access token.

    The claims are the ones `current_user._verify` requires and no others:
    membership and role are never claims (D52) -- the API reads them from the
    database on every request.
    """
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    from api.deps.current_user import set_jwks

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    kid = f"live-e2e-{int(time.time())}"
    public_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    public_jwk.update({"kid": kid, "alg": "RS256", "use": "sig"})
    set_jwks({"keys": [public_jwk]})

    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": fixtures["user_id"],
            "email": fixtures["user_email"],
            "aud": "authenticated",
            "role": "authenticated",
            "aal": "aal1",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
        },
        key,
        algorithm="RS256",
        headers={"kid": kid},
    )
    return {
        "token": token,
        "kid": kid,
        "expires_at": (now + timedelta(seconds=ttl_seconds)).isoformat(),
    }


def write_handoff(document: dict) -> None:
    path = handoff_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write-then-rename: the Node side polls for this file and must never read a
    # half-written token.
    scratch = path.with_suffix(".tmp")
    scratch.write_text(json.dumps(document, indent=2), encoding="utf-8")
    os.replace(scratch, path)


def main() -> None:
    db_url = _env("SUPABASE_DB_URL", DEFAULT_DB_URL)
    slug = _env("LIVE_TENANT_SLUG", "acme")
    email = _env("LIVE_USER_EMAIL", "analyst@acme.example")
    competitors = [
        name.strip()
        for name in _env("LIVE_COMPETITORS", "Competitor A,Competitor B").split(",")
        if name.strip()
    ]
    ttl = int(_env("LIVE_TOKEN_TTL", "3600"))
    host = _env("LIVE_API_HOST", "127.0.0.1")
    port = int(_env("LIVE_API_PORT", "8000"))

    fixtures = asyncio.run(resolve_fixtures(db_url, slug, email, competitors))
    minted = mint(fixtures, ttl)
    write_handoff(
        {
            **fixtures,
            **minted,
            "api_base_url": f"http://{host}:{port}",
            "handoff_written_at": datetime.now(timezone.utc).isoformat(),
        }
    )

    print(
        f"live api: {slug} tenant={fixtures['tenant_id']} "
        f"user={fixtures['user_email']} kid={minted['kid']}",
        flush=True,
    )

    import uvicorn

    from api.main import create_app

    uvicorn.run(create_app(), host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()

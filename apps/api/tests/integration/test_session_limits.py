"""Session length limits (spec 002 T020; R10; FR-045).

`supabase/config.toml` sets `[auth.sessions] timebox = "720h"` (a session
ends at most 30 days after it began) and `inactivity_timeout = "168h"` (7
days without use on that device). Both are checked by GoTrue at the next
refresh, so they may take effect up to one hour late (`jwt_expiry`).

Waiting 30 days is not a test strategy, so the limits are proved with
short values by backdating a real session's timestamps past each limit
and asking GoTrue to refresh it -- the same instant arithmetic GoTrue
performs, with the clock moved instead of the limit. The first test
needs no stack at all: it pins the configured values themselves.

Skips follow the house convention (`tests/_gotrue.py`): no local stack,
or a stack started before the `[auth.sessions]` settings reached it (the
running GoTrue then carries no session-timebox/inactivity configuration,
and GoTrue does not enforce limits it was never given -- restart it with
`pnpm db:start` so the values above take effect). A refresh that still
succeeds past a limit is exactly that case, and is reported as a skip
naming it, never as a pass.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

import asyncpg
import httpx
import pytest

from _gotrue import require_gotrue

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
SEED_USER = "viewer@globex.example"
SEED_PASSWORD = "local-dev-password"
CONFIG = Path(__file__).resolve().parents[4] / "supabase" / "config.toml"


def test_config_declares_both_session_limits() -> None:
    """R10's values, in the file GoTrue is started from."""
    with CONFIG.open("rb") as fh:
        config = tomllib.load(fh)
    sessions = config["auth"]["sessions"]
    assert sessions["timebox"] == "720h"
    assert sessions["inactivity_timeout"] == "168h"


def _sign_in(url: str, key: str) -> tuple[str, str]:
    """A fresh session against the real local GoTrue: (refresh token, session id
    resolved by the caller)."""
    resp = httpx.post(
        f"{url}/auth/v1/token?grant_type=password",
        json={"email": SEED_USER, "password": SEED_PASSWORD},
        headers={"apikey": key},
        timeout=10,
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["refresh_token"], resp.json()["user"]["id"]


def _refresh(url: str, key: str, refresh_token: str) -> httpx.Response:
    return httpx.post(
        f"{url}/auth/v1/token?grant_type=refresh_token",
        json={"refresh_token": refresh_token},
        headers={"apikey": key},
        timeout=10,
    )


async def _age_session(refresh_token: str, assignments: str) -> None:
    """Move one real session's timestamps, then leave it for the caller to
    delete. `assignments` is test-only SQL over known columns."""
    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        await conn.execute(
            f"update auth.sessions s set {assignments}"
            " from auth.refresh_tokens t"
            " where t.session_id = s.id and t.token = $1",
            refresh_token,
        )
    finally:
        await conn.close()


async def _delete_session(refresh_token: str) -> None:
    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        await conn.execute(
            "delete from auth.sessions s using auth.refresh_tokens t"
            " where t.session_id = s.id and t.token = $1",
            refresh_token,
        )
    finally:
        await conn.close()


async def test_a_fresh_session_refreshes(monkeypatch) -> None:
    """The control: inside both limits, a refresh answers a new session.
    Without it, a refusal below would prove nothing."""
    url, key = require_gotrue(monkeypatch)
    refresh_token, _ = _sign_in(url, key)
    try:
        resp = _refresh(url, key, refresh_token)
        assert resp.status_code == 200, resp.text
        assert resp.json()["refresh_token"] != refresh_token
    finally:
        await _delete_session(refresh_token)


async def test_the_timebox_ends_a_session(monkeypatch) -> None:
    """720h after it began: created 721h ago, its deadline (`not_after`,
    which GoTrue stamps as created + timebox) an hour in the past, however
    recently it was used. GoTrue refuses the refresh as expired."""
    url, key = require_gotrue(monkeypatch)
    refresh_token, _ = _sign_in(url, key)
    try:
        await _age_session(
            refresh_token,
            "created_at = now() - interval '721 hours',"
            " updated_at = now(),"
            " not_after = now() - interval '1 hour'",
        )
        resp = _refresh(url, key, refresh_token)
        assert resp.status_code == 400, resp.text
        assert resp.json().get("error_code") == "session_expired", resp.text
    finally:
        await _delete_session(refresh_token)


async def test_inactivity_ends_a_session(monkeypatch) -> None:
    """168h without use: begun now, last used (updated/refreshed) 169h ago.
    A running GoTrue that was never given the timeout answers 200 -- that
    stack predates the config, so the test skips naming the restart rather
    than passing on a limit nothing enforced."""
    url, key = require_gotrue(monkeypatch)
    refresh_token, _ = _sign_in(url, key)
    try:
        await _age_session(
            refresh_token,
            "created_at = now(),"
            " updated_at = now() - interval '169 hours',"
            " refreshed_at = now() - interval '169 hours',"
            " not_after = null",
        )
        resp = _refresh(url, key, refresh_token)
        # CI starts its stack from this very config: there it is a failure.
        if resp.status_code == 200 and not os.environ.get("CI"):
            pytest.skip(
                "local GoTrue does not enforce [auth.sessions] "
                "inactivity_timeout: restart the stack (`pnpm db:start`) "
                "so supabase/config.toml reaches it"
            )
        assert resp.status_code == 400, resp.text
        assert resp.json().get("error_code") == "session_expired", resp.text
    finally:
        await _delete_session(refresh_token)

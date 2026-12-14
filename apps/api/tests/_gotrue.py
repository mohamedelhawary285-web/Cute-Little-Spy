"""Where the local GoTrue is, for the tests that need the real identity
provider (T052, T054). Not a fixture module: imported by those tests only.

The URL and publishable key come from `API_AUTH_URL` and
`SUPABASE_PUBLISHABLE_KEY` when set, and otherwise from `supabase status`
(the CLI the CI job and `pnpm run db:start` already use). The publishable key
is public by design; nothing secret is read. With neither, the tests skip
with the reason, rather than pass without a provider.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from functools import cache

import httpx
import pytest


@cache
def gotrue() -> tuple[str, str] | None:
    url = os.environ.get("API_AUTH_URL", "").strip()
    key = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if url and key:
        return url.rstrip("/"), key
    for cmd in (["supabase"], ["npx", "--no-install", "supabase"]):
        exe = shutil.which(cmd[0])
        if exe is None:
            continue
        try:
            out = subprocess.run(
                [exe, *cmd[1:], "status", "-o", "env"],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            ).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        env = {}
        for line in out.splitlines():
            name, sep, value = line.partition("=")
            if sep:
                env[name.strip()] = value.strip().strip('"')
        url = env.get("API_URL", "")
        key = env.get("PUBLISHABLE_KEY") or env.get("ANON_KEY", "")
        if url and key:
            return url.rstrip("/"), key
    return None


def require_gotrue(monkeypatch: pytest.MonkeyPatch) -> tuple[str, str]:
    """Point the sign-in proxy at the local GoTrue, or skip with the reason."""
    found = gotrue()
    if found is None:
        pytest.skip("no local GoTrue: run `pnpm run db:start`")
    url, key = found
    try:
        health = httpx.get(f"{url}/auth/v1/health", headers={"apikey": key}, timeout=5)
    except httpx.HTTPError:
        pytest.skip("local GoTrue is not reachable")
    if health.status_code != 200:
        pytest.skip(f"local GoTrue unhealthy (HTTP {health.status_code})")
    monkeypatch.setenv("API_AUTH_URL", url)
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", key)
    return url, key

"""The per-request transaction and its RLS injection (spec 001 T030).

Two properties make this file load-bearing, and both fail silently if lost.

**The claims and the role must live inside one transaction.** `set local` and
`set_config(..., is_local => true)` last until the end of the *current*
transaction. asyncpg autocommits a bare `execute`, so each statement would end
its own implicit transaction and both settings would be discarded before the
next query ran. RLS would then evaluate with `auth.uid()` null — and because
`api_user` is `noinherit`, it would also hold no table privilege, so the
request would fail confusingly rather than leak. The transaction is what makes
the pipeline work at all.

**The connection role must not be a superuser, a table owner, or BYPASSRLS.**
RLS is not enforced for any of the three, so a deployment pointed at the wrong
DSN would serve every tenant's rows while every test still passed.
`connect()` asserts all three before handing the pool over, so a
misconfiguration is a startup failure rather than a silent disclosure.
"""

from __future__ import annotations

import asyncio
import json
import os
import weakref
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator
from uuid import UUID

import asyncpg

__all__ = ["DEFAULT_DSN", "close_pool", "get_pool", "request_connection"]

#: The password is runtime-supplied: `create_api_user.sql` takes it as a
#: parameter so it never enters the change history. The fallback is the local
#: stack's conventional value - the local-only password that script was run
#: with on this machine - and the assertions below are what keep a real
#: deployment honest, whatever DSN it is given.
DEFAULT_DSN = "postgresql://api_user:local_dev_password@localhost:54322/postgres"

_pool: asyncpg.Pool | None = None

#: Guards the lazy creation of ``_pool``, one lock per event loop.
#:
#: A single module-level ``asyncio.Lock`` would be wrong here: a lock that has
#: ever had to WAIT binds itself to the loop it waited on, and the pytest
#: suite runs each test on a fresh event loop. The second loop to make the
#: lock wait would be refused with "is bound to a different event loop".
#: Keying the locks by the running loop keeps the guarantee -- one creation
#: at a time -- in every loop the process uses.
_pool_locks: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = (
    weakref.WeakKeyDictionary()
)


def _pool_lock() -> asyncio.Lock:
    """The creation lock for the running loop."""
    loop = asyncio.get_running_loop()
    lock = _pool_locks.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _pool_locks[loop] = lock
    return lock


def dsn() -> str:
    return os.environ.get("SUPABASE_API_DB_URL", DEFAULT_DSN)


async def _assert_rls_applies(conn: asyncpg.Connection) -> None:
    """Refuse a connection role RLS would not be enforced for."""
    role, is_super, bypass = await conn.fetchrow(
        """
        select current_user::text, rolsuper, rolbypassrls
          from pg_roles where rolname = current_user
        """
    )
    if is_super:
        raise RuntimeError(
            f"refusing to serve: connected as superuser {role!r}. Row-level "
            "security is not enforced for a superuser, so every tenant's rows "
            "would be readable. Point SUPABASE_API_DB_URL at api_user."
        )
    if bypass:
        raise RuntimeError(
            f"refusing to serve: {role!r} holds BYPASSRLS (FR-052 forbids it "
            "on any application role)."
        )
    owns = await conn.fetchval(
        """
        select exists (
          select 1 from pg_class c join pg_namespace n on n.oid = c.relnamespace
           where n.nspname = 'public' and c.relkind = 'r'
             and c.relowner = (select oid from pg_roles where rolname = current_user)
        )
        """
    )
    if owns:
        raise RuntimeError(
            f"refusing to serve: {role!r} owns application tables in public, "
            "and RLS is not enforced for a table's owner."
        )


async def get_pool() -> asyncpg.Pool:
    """The one shared pool, created once.

    The creation is SERIALIZED. Two requests arriving together on a cold
    start would otherwise both see ``_pool is None``, both call
    ``create_pool``, and the second assignment would orphan the first pool:
    its connections are never closed and ``close_pool`` can only reach the
    one still held in the module. The budget is per pool, so a burst of
    concurrent cold requests would multiply the intended connection count
    by the size of the burst, against a database that has a finite number of
    connections to give.

    The re-check inside the lock is what makes it correct rather than merely
    serialized: a request that waited for the lock must see the pool the
    winner created instead of building a second one.
    """
    global _pool
    if _pool is None:
        async with _pool_lock():
            if _pool is None:
                _pool = await asyncpg.create_pool(
                    dsn(),
                    min_size=1,
                    max_size=10,
                    # Required behind Supavisor in transaction mode, where a pooled
                    # connection is not the same backend between statements, and
                    # harmless against a direct connection — so production and the
                    # tests behave identically.
                    statement_cache_size=0,
                    init=_assert_rls_applies,
                )
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


@asynccontextmanager
async def request_connection(
    *,
    user_id: UUID | str | None = None,
    email: str | None = None,
    aal: str = "aal1",
) -> AsyncIterator[asyncpg.Connection]:
    """One request, one transaction, acting as one person.

    The transaction is always rolled back on an exception and committed only on
    a clean exit, so a handler that raises cannot leave a partial write — which
    matters most for the paths that write an audit row beside a change.

    With no `user_id` the connection stays unauthenticated: the role is still
    switched to `authenticated` so table grants apply as they will in
    production, but `auth.uid()` is null and every policy that consults it
    refuses. That is the honest shape of an anonymous request against a
    tenant-scoped surface, rather than a connection with no role at all.
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        tx = conn.transaction()
        await tx.start()
        try:
            if user_id is not None:
                claims: dict[str, Any] = {
                    "sub": str(user_id),
                    "role": "authenticated",
                    "aal": aal,
                }
                if email:
                    claims["email"] = email
                await conn.execute(
                    "select set_config('request.jwt.claims', $1, true)",
                    json.dumps(claims),
                )
            # Last, and inside the transaction: this is what engages RLS for
            # everything that follows. `api_user` is noinherit, so before this
            # statement it holds no privilege on any table.
            await conn.execute("set local role authenticated")
            yield conn
        except BaseException:
            await tx.rollback()
            raise
        else:
            await tx.commit()

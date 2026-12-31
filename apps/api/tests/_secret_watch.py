"""Looks for the secret of an invitation link in every test (spec 002 T101; SC-007).

`conftest.py` runs one `SecretWatch` around each test. It learns every secret
the API puts in a link, keeps every answer and every log record, and fails the
test if a secret, or the hash that is stored for it, is in any of them. The
`world` of `integration/_invitation_fixtures.py` asks it about the audit rows
before it deletes them.
"""

from __future__ import annotations

import base64
import hashlib
import logging
from typing import Any

import httpx

#: Every table that records who did what.
AUDIT_TABLES = (
    "public.audit_log",
    "public.platform_audit_log",
    "public.security_events",
)


def forms(secret: str) -> tuple[str, ...]:
    """The secret, and its hash as a log or a JSON body would write it."""
    digest = hashlib.sha256(secret.encode()).digest()
    return secret, digest.hex(), base64.b64encode(digest).decode()


class SecretWatch(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.setFormatter(logging.Formatter("%(message)s"))  # with the traceback
        self.secrets: set[str] = set()
        self.logged: list[str] = []
        self.answered: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.logged.append(f"{self.format(record)} {vars(record)}")

    def install(self, monkeypatch: Any) -> None:
        from api import mail

        make_link, start = mail.invitation_link, httpx.ASGITransport.__init__

        def invitation_link(locale: str, token: str) -> str:
            self.secrets.add(token)
            return make_link(locale, token)

        def init(transport: httpx.ASGITransport, app: Any, *args: Any, **kw: Any):
            start(transport, self._listening(app), *args, **kw)

        monkeypatch.setattr(mail, "invitation_link", invitation_link)
        monkeypatch.setattr(httpx.ASGITransport, "__init__", init)

    def _listening(self, app: Any) -> Any:
        async def listening(scope: Any, receive: Any, send: Any) -> None:
            body: list[bytes] = []

            async def keep(message: Any) -> None:
                if message["type"] == "http.response.start":
                    self.answered.append(str(message.get("headers")))
                body.append(message.get("body", b""))
                await send(message)

            try:
                await app(scope, receive, keep)
            finally:
                self.answered.append(b"".join(body).decode("utf-8", "replace"))

        return listening

    def leaks(self) -> list[str]:
        """Where a secret was seen. Never the secret: this goes into CI's log."""
        places = {"a log": self.logged, "an answer": self.answered}
        return [
            f"the secret of an invitation link, or its hash, is in {where}"
            for where, texts in places.items()
            if any(
                form in text
                for s in self.secrets
                for form in forms(s)
                for text in texts
            )
        ]

    async def stored(self, op: Any) -> list[str]:
        """The audit tables that hold a secret."""
        wanted = [form for s in self.secrets for form in forms(s)]
        return [
            table
            for table in AUDIT_TABLES
            if await op.fetchval(
                f"select exists (select 1 from {table} t, unnest($1::text[]) s"
                " where strpos(t::text, s) > 0)",
                wanted,
            )
        ]

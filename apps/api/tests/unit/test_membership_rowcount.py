"""A membership write that matches no row is never audited as a change.

RLS refuses an UPDATE or DELETE by matching nothing, without an error -- for
example when the acting Admin is demoted between the locked read and the
write. The service must turn that into `RecordNotFound` (the request then
rolls back, audit row included) instead of recording a change that did not
happen.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from py_core.repositories.base import RecordNotFound
from py_core.services.membership_service import MembershipService


class _ZeroRows:
    """A connection whose lookups find the member but whose writes match nothing."""

    def __init__(self) -> None:
        self.audited: list[Any] = []

    async def fetchrow(self, query: str, *args: Any) -> dict[str, Any]:
        return {
            "id": uuid.uuid4(),
            "user_id": args[1],
            "role": "viewer",
            "full_name": None,
            "created_at": None,
        }

    async def fetch(self, query: str, *args: Any) -> list[Any]:
        return []

    async def fetchval(self, query: str, *args: Any) -> Any:
        return None

    async def execute(self, query: str, *args: Any) -> str:
        if "audit.write" in query:
            self.audited.append(args)
            return "SELECT 1"
        return "DELETE 0" if query.lstrip().startswith("delete") else "UPDATE 0"


@pytest.mark.parametrize("operation", ["change_role", "remove", "transfer"])
async def test_a_write_matching_no_row_raises_and_is_not_a_change(operation) -> None:
    conn = _ZeroRows()
    service = MembershipService(conn, uuid.uuid4())
    target = uuid.uuid4()
    with pytest.raises(RecordNotFound):
        if operation == "change_role":
            await service.change_role(target, "analyst")
        elif operation == "remove":
            await service.remove(target)
        else:
            await service.transfer_ownership(uuid.uuid4(), target)
    if operation != "remove":
        # remove writes its row first by design; the raise rolls it back.
        assert conn.audited == []

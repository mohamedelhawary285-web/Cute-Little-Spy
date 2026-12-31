"""The three contract tests of spec 001 http-api.md §5 (T032).

These tests make the gap between the frozen contract and the built surface a
build failure rather than a discovery:

* **Snapshot** — the document served at `/openapi.json` equals
  `contracts/openapi.foundation.json`. Adding or changing a route without
  regenerating the snapshot in the same pull request fails here.
* **Tagging** — every app route carries `x-contract-status`, and the `stable`
  set is exactly what `contracts/stable.txt` declares: an unregistered
  promotion fails, and so does silently demoting a frozen route to draft.
* **Not-implemented** — every stable operation is either implemented (present
  in the app's route table) or named in `contracts/not_implemented.txt`, and
  nothing is both implemented and declared missing.
"""

from __future__ import annotations

import asyncio
import json
import sys
import uuid
from pathlib import Path

from api.contract import (
    CONTRACTS_DIR,
    is_implemented,
    iter_api_routes,
    openapi_document,
    read_list,
)
from api.main import create_app


def test_snapshot() -> None:
    """The generated document is byte-equal to the checked-in snapshot."""
    generated = openapi_document(create_app())
    snapshot_path = CONTRACTS_DIR / "openapi.foundation.json"
    assert snapshot_path.exists(), (
        "contracts/openapi.foundation.json is missing -- regenerate it with "
        "the command in contracts/README.md"
    )
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    assert generated == snapshot


def test_tagging() -> None:
    """Every app route carries a contract status, and the stable set matches."""
    app = create_app()
    stable_file = read_list("stable.txt")

    statuses: dict[str, str] = {}
    for route in iter_api_routes(app):
        status = getattr(route.endpoint, "__contract_status__", None)
        assert status in ("stable", "draft"), (
            f"{route.methods} {route.path} carries no @contract(...) status -- "
            "every app route is tagged stable or draft"
        )
        for method in sorted(route.methods):
            if method in ("HEAD", "OPTIONS"):
                continue
            statuses[f"{method} {route.path}"] = status

    tagged_stable = {op for op, status in statuses.items() if status == "stable"}
    unregistered = tagged_stable - stable_file
    assert not unregistered, (
        f"routes tagged stable but absent from contracts/stable.txt: "
        f"{sorted(unregistered)} -- promotion is an edit to that file in the "
        "same pull request, never a decorator changed in passing"
    )

    # And the other direction: an operation the contract froze as stable must
    # not be silently demoted to draft in code.
    in_app = set(statuses)
    demoted = {op for op in stable_file & in_app if statuses[op] != "stable"}
    assert not demoted, (
        f"operations frozen as stable in contracts/stable.txt but tagged "
        f"draft in code: {sorted(demoted)}"
    )


def test_not_implemented() -> None:
    """Every stable operation is implemented or declared missing -- never both."""
    app = create_app()
    stable_file = read_list("stable.txt")
    declared_gap = read_list("not_implemented.txt")

    implemented: set[str] = set()
    for op in stable_file:
        method, _, path = op.partition(" ")
        for route in iter_api_routes(app):
            # A route declared with `contract(..., implemented=False)` answers
            # 501 by design (T059): its shape is published, its behaviour is
            # a later spec's, so it counts as a declared gap.
            if route.path == path and method in route.methods and is_implemented(route):
                implemented.add(op)
                break

    unexplained = stable_file - implemented - declared_gap
    assert not unexplained, (
        f"stable operations neither implemented nor declared in "
        f"contracts/not_implemented.txt: {sorted(unexplained)}"
    )

    phantom = implemented & declared_gap
    assert not phantom, (
        f"operations implemented in the app but still declared missing in "
        f"contracts/not_implemented.txt: {sorted(phantom)} -- remove their "
        "lines in the pull request that implements them"
    )


def test_client_status_matches_the_snapshot() -> None:
    """The generated client's `responseStatus` is the operation's declared
    success status: a 204 stays 204 (it once fell back to 200 for any 2xx
    without a body) and a 201 stays 201."""
    import re

    doc = json.loads((CONTRACTS_DIR / "openapi.foundation.json").read_text("utf-8"))
    client = (CONTRACTS_DIR.parent / "packages/api-client/src/index.ts").read_text(
        "utf-8"
    )
    generated = dict(
        re.findall(r"\n  (\w+): \{\n[\s\S]*?\n    responseStatus: (\d{3})\n", client)
    )
    checked = 0
    for operations in doc["paths"].values():
        for operation in operations.values():
            codes = sorted(
                c for c in operation.get("responses", {}) if c.startswith("2")
            )
            with_body = [
                c
                for c in codes
                if "application/json" in operation["responses"][c].get("content", {})
            ]
            expected = (with_body or codes or ["200"])[0]
            assert generated.get(operation["operationId"]) == expected, operation[
                "operationId"
            ]
            checked += 1
    assert checked == len(generated)
    assert "204" in generated.values() and "201" in generated.values()


def test_the_document_publishes_what_the_routes_enforce() -> None:
    """Review findings (Wave 2): the snapshot let a client omit what the API
    refuses without. X-Tenant-Id is required wherever declared; every FX write
    requires its expected base and declares base_currency_moved (409) and
    expected_base_currency_required (422); pages always carry next_cursor;
    and no internal `x-` marker leaks into the published document."""
    doc = json.loads((CONTRACTS_DIR / "openapi.foundation.json").read_text("utf-8"))
    for operations in doc["paths"].values():
        for operation in operations.values():
            assert "x-problems" not in operation
            assert "x-required-headers" not in operation
            for parameter in operation.get("parameters", []):
                if parameter["name"] == "X-Tenant-Id":
                    assert parameter["required"] is True, operation["operationId"]
    fx = doc["paths"]["/fx-rates"]["post"], doc["paths"]["/fx-rates/{id}"]["patch"]
    for operation in fx:
        schema = operation["requestBody"]["content"]["application/json"]["schema"]
        assert "expected_base_currency" in schema["required"]
    for operation in (*fx, doc["paths"]["/fx-rates/{id}"]["delete"]):
        assert "409" in operation["responses"]
        assert "expected_base_currency_required" in json.dumps(
            operation["responses"]["422"]
        )
    delete = doc["paths"]["/fx-rates/{id}"]["delete"]
    assert any(
        p["name"] == "X-Expected-Base-Currency" and p["required"]
        for p in delete["parameters"]
    )
    for name, schema in doc["components"]["schemas"].items():
        if name.endswith("Page") and "next_cursor" in schema.get("properties", {}):
            assert "next_cursor" in schema["required"], name


def test_the_served_document_is_the_same_on_every_request() -> None:
    """Review finding: post-processing edited FastAPI's cached schema in
    place, so a second `/openapi.json` lost the FX 422 problem the first one
    published. Two calls must give the same document."""
    app = create_app()
    first = json.dumps(app.openapi(), sort_keys=True)
    second = json.dumps(app.openapi(), sort_keys=True)
    assert first == second
    assert "expected_base_currency_required" in second


# ---------------------------------------------------------------------------
# T081 / T039: Schemathesis over the stable operations
# ---------------------------------------------------------------------------


def _seed_fuzz_tenant(token_factory):
    """A committed tenant + owner for the fuzz run, with its auth headers.

    Committed rather than inside the rolled-back `db_session`: the ASGI app
    opens its own connections, exactly as the integration worlds do. The
    tenant is disposable, so generated writes cannot touch the seed.
    """
    import asyncpg

    sys.path.insert(0, str(Path(__file__).parent / "integration"))
    import _market_data_fixtures as md  # noqa: PLC0415

    async def setup():
        tag = uuid.uuid4().hex[:10]
        op = await asyncpg.connect(md.ADMIN_DSN, statement_cache_size=0)
        try:
            ids = dict(await op.fetchrow(md.STOCK_SQL, f"fuzz-{tag}", "own"))
            user_id = uuid.uuid4()
            email = f"fuzz-{tag}@schemathesis.example"
            await op.execute(
                "insert into auth.users (id, instance_id, aud, role, email,"
                " encrypted_password, email_confirmed_at, created_at, updated_at,"
                " raw_app_meta_data, raw_user_meta_data) values ($1,"
                " '00000000-0000-0000-0000-000000000000', 'authenticated',"
                " 'authenticated', $2, '', now(), now(), now(), '{}', '{}')",
                user_id,
                email,
            )
            await op.execute(
                "insert into public.memberships (tenant_id, user_id, role, created_by)"
                " values ($1, $2, 'owner', $2)",
                ids["tenant"],
                user_id,
            )
            token = token_factory(user_id=user_id, email=email)
            return (
                ids["tenant"],
                user_id,
                {
                    "Authorization": f"Bearer {token}",
                    "X-Tenant-Id": str(ids["tenant"]),
                },
            )
        finally:
            await op.close()

    return asyncio.run(setup())


def _drop_fuzz_tenant(tenant, user_id) -> None:
    import asyncpg

    sys.path.insert(0, str(Path(__file__).parent / "integration"))
    import _market_data_fixtures as md  # noqa: PLC0415

    async def teardown():
        op = await asyncpg.connect(md.ADMIN_DSN, statement_cache_size=0)
        try:
            await op.execute("delete from public.tenants where id = $1", tenant)
            await op.execute(
                """
                delete from auth.users u where u.id = $1
                   and not exists (select 1 from public.security_events s where s.actor_id = u.id)
                   and not exists (select 1 from public.audit_log l where l.actor_id = u.id)
                """,
                user_id,
            )
        finally:
            await op.close()

    asyncio.run(teardown())


def test_schemathesis_over_the_stable_operations(
    token_factory, jwks, monkeypatch
) -> None:
    """No 5xx and every response matches the schema, for every stable operation.

    One generated case per operation: this is the contract's shape check, not a
    load test. The schema is the app's own served document, so a route that
    published one shape and returned another fails here. Writes land in a
    disposable tenant that is deleted afterwards.

    `/auth/*` is excluded: those routes forward to the GoTrue proxy, an
    external integration this suite does not run (their contract is covered by
    `test_auth_routes.py` with the proxy mocked). Everything else, health
    included, is exercised.
    """
    from schemathesis import openapi
    from schemathesis.specs.openapi.checks import response_schema_conformance

    from api.deps.current_user import set_jwks

    # The readiness route reports an empty JWKS as unavailable, correctly; the
    # suite's own key set is what makes this process ready.
    set_jwks(jwks)
    # A generated invitation must not become a real email.
    monkeypatch.delenv("RESEND_API_KEY", raising=False)

    tenant, user_id, headers = _seed_fuzz_tenant(token_factory)
    try:
        schema = openapi.from_asgi("/openapi.json", create_app())
        stable = read_list("stable.txt")
        excluded = {op for op in stable if op.startswith("POST /auth/")}
        exercised: set[str] = set()
        failures: list[str] = []
        for result in schema.get_all_operations():
            try:
                operation = result.ok()
            except AttributeError:  # an Err wrapper: the document has no such op
                continue
            key = f"{operation.method.upper()} {operation.path}"
            if key not in stable or key in excluded:
                continue
            exercised.add(key)
            try:
                # Deterministic generation: `.example()` alone draws a new
                # random case every run, so an intermittent 500 found once could
                # not be replayed. `derandomize` fixes the seed; one example per
                # operation is the contract shape check this test is for.
                from hypothesis import HealthCheck, find, settings  # noqa: PLC0415

                case = find(
                    schema.get_case_strategy(operation),
                    lambda _: True,
                    settings=settings(
                        max_examples=1,
                        derandomize=True,
                        deadline=None,
                        suppress_health_check=list(HealthCheck),
                    ),
                )
            except Exception as exc:  # noqa: BLE001 - an unsatisfiable parameter is a finding
                failures.append(f"{key}: could not generate a case: {exc}")
                continue
            if case is None:
                continue
            try:
                # No server error, ever: that is the hard assertion. Then the
                # body of every DOCUMENTED status must match its schema.
                #
                # Two classes are deliberately not failures here:
                # - an undocumented 4xx (an item route's 404, mostly): a
                #   documentation gap, recorded below rather than treated as a
                #   leak -- an undocumented 2xx would still fail;
                # - a schema-valid request the route refuses with its
                #   documented 422 (all-optional PATCH bodies, Decimal as
                #   number-or-string): request-schema precision, its own pass.
                response = case.call(headers=headers)
                documented = case.operation.responses.get(str(response.status_code))
                # 501 is the declared answer of a stable-but-unimplemented
                # operation (`POST /invitations/accept` for now), not a server
                # error; any other 5xx is a hard failure.
                assert response.status_code < 500 or (
                    response.status_code == 501 and documented is not None
                ), f"server error {response.status_code}: {response.content[:300]!r}"
                case.validate_response(response, checks=[response_schema_conformance])
                if documented is None:
                    assert (
                        400 <= response.status_code < 500
                    ), f"undocumented non-4xx status {response.status_code}"
            except Exception as exc:  # noqa: BLE001 - collected, reported together
                failures.append(f"{key}: {type(exc).__name__}: {exc}")

        assert (
            exercised | excluded == stable
        ), f"stable operations not exercised: {sorted(stable - exercised - excluded)}"
        assert not failures, "\n\n".join(failures)
    finally:
        _drop_fuzz_tenant(tenant, user_id)

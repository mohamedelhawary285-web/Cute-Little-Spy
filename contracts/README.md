# Contracts

The published API contract of the Cute Little Spy API: the frozen OpenAPI
document, the stable set, and the declared gap. These files are checked in at
the repo root — not under `apps/api` — because the generated client
(`packages/api-client`) and the frontend read the same documents the contract
tests assert on.

## Files

| File | What it is |
|---|---|
| `openapi.foundation.json` | The generated OpenAPI 3.1 document with each operation's `x-contract-status`, snapshotted at the last deliberate regeneration. The contract test asserts the document served at `/openapi.json` equals it — a route change without a regeneration fails the build. |
| `stable.txt` | Every operation the contract freezes as `stable` (spec `001` http-api.md §2). Promotion and demotion are edits to this file in the same pull request as the code — never a decorator changed in passing. |
| `not_implemented.txt` | Stable operations not yet in the app. Every stable operation must be either implemented or named here, so the gap between the frozen contract and the built surface is declared rather than discovered. An operation's line is removed in the same pull request that implements it. |
| `CHANGELOG.md` | The promotion history, newest first. |

## The stability rule

An operation may be tagged `stable` only once its tables and RLS exist
(constitution, Development Workflow). `draft` is the honest state of a route
that exists but is not yet proven. Promotion changes, in **one** pull request:

1. the operation's `@contract(...)` decorator in `apps/api`,
2. its entry in `stable.txt` (if new to the stable set) and its removal from
   `not_implemented.txt`,
3. a regenerated `openapi.foundation.json`,
4. a `CHANGELOG.md` entry.

## Regenerating the snapshot

```sh
cd apps/api
uv run python -c "import json; from api.contract import openapi_document; from api.main import create_app; print(json.dumps(openapi_document(create_app()), indent=2, sort_keys=True))" > ../../contracts/openapi.foundation.json
```

Run it from the repo root with the workspace venv active; the output is
deterministic for a given route table.

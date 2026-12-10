# Contract changelog

Newest first. A promotion is recorded here in the same pull request that
changes the decorator, `stable.txt`, `not_implemented.txt` or
`openapi.foundation.json`.

## 2026-12-10 — foundation contract machinery lands (spec 001 T032)

- `contracts/` created: the OpenAPI snapshot, the stable set, the declared gap.
- `GET /healthz`, `GET /readyz` — `stable` (implemented; no tables of their own).
- `GET /tenant` — `stable` (implemented and pipeline-proven; its table and RLS
  exist since spec `001`, so the frozen §2.3 status is now honest in code).
- `GET /openapi.json` serves the same document the snapshot test asserts on,
  with each operation's `x-contract-status`.
- Declared gap (`not_implemented.txt`): the remaining 23 stable operations of
  spec `001` §2 — auth (`002`), members, regions, assignments, audit-log and
  invitations (`002`), `PATCH /me`, `PATCH /tenant` settings.

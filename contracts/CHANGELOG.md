# Contract changelog

Newest first. A promotion is recorded here in the same pull request that
changes the decorator, `stable.txt`, `not_implemented.txt` or
`openapi.foundation.json`.

## 2026-12-14 — spec 004 Wave 2: the market-data write surface, as `draft`

- 56 new operations, all `x-contract-status: draft` (spec 004 http-api: "all routes start
  `draft`"): `GET`/`POST /{d}` and `GET`/`PATCH`/`DELETE /{d}/{id}` for `companies`, `products`,
  `features`, `market-share`, `revenue`, `reviews`, `messaging`, `headcount`, `store-images`,
  `fx-rates`; and `POST`/`PATCH`/`DELETE` for `prices` and `locations`, whose reads already existed.
- `GET /prices`, `/prices/{price_id}`, `/locations`, `/locations/{location_id}` gain the opt-in
  `review_state` query parameter (C18). Without it they are unchanged.
- New problem slugs: `base_currency_moved` (409), `expected_base_currency_required` (422).
- `packages/api-client` regenerated: 88 operations, 65 schemas.
- Review corrections (same day): `X-Tenant-Id` is `required: true` on every operation that declares
  it (the generated client still omits it per call; the web wrapper sets it); FX writes require
  `expected_base_currency` / `X-Expected-Base-Currency` and declare `base_currency_moved` (409) and
  `expected_base_currency_required` (422, `oneOf` with `ValidationProblem`) over a new `Problem`
  schema; every `*Page` requires `next_cursor` (nullable); `MarketShareCreate` states the
  exactly-one-subject rule (`allOf`/`oneOf`); location bodies state `lat`/`long` as two
  numbers, two nulls, or neither (`allOf`/`oneOf`); the expected base (body field and DELETE
  header) is a non-null `^[A-Z]{3}$` code; decimal fields publish their string syntax and
  precision limits. The served `/openapi.json` is now identical on every request (it was
  post-processed in FastAPI's cache and lost the FX 422 on the second call).

## 2026-12-14 — spec 001 Wave 1: the foundation surface implemented

- Implemented, already `stable` in `stable.txt`, so removed from
  `not_implemented.txt`: `POST /auth/sign-in`, `POST /auth/magic-link`,
  `POST /auth/password-reset` (§2.2); `GET /me`, `PATCH /me`, `PATCH /tenant`
  (§2.3); the four members operations (§2.4); the four regions operations
  (§2.5); the three assignments operations (§2.6); `GET /audit-log` (§2.7).
- The five invitation operations (§2.8) are now **declared in the app** with
  their final request and response shapes (`contract("stable",
  implemented=False)`), answer `501`, and stay in `not_implemented.txt` until
  spec `002`.
- Every list answers `{items, next_cursor}` with an opaque keyset cursor and
  `limit` ≤ 200 (§1).
- Schema refusals are now the `validation_failed` problem with
  `errors: [{field, code}]` -- never FastAPI's default body, and never the
  submitted value. `rate_limited` carries `Retry-After`.
- `packages/api-client` regenerated: 32 operations.
- The document now says what the API does (review findings): every
  tenant-scoped operation declares the `X-Tenant-Id` header; every operation
  that validates input declares its 422 as the `validation_failed` problem
  (`ValidationProblem`, `application/problem+json`) instead of FastAPI's
  `HTTPValidationError`, which no response ever carried; `GET /audit-log`
  declares its JSON page (`AuditLogPage`); and the generated client reports
  `204` for the seven no-content operations instead of falling back to `200`.

## 2026-12-11 — spec 010 analysis routes registered as `draft` (T025)

- `GET /analysis/comparison` and `GET /analysis/dashboard/executive` remain
  `x-contract-status: draft` in `contracts/openapi.foundation.json` (and are
  **not** added to `stable.txt` / `not_implemented.txt`, which list the frozen
  spec-001 stable set only).
- Why not `stable` yet: the operations are implemented and their tables/RLS
  exist (migrations 0023–0039), but spec 010's own promotion gate (T091) is not
  met — the feature's acceptance/pgTAP/pytest evidence and the full US9–US14
  verification are still in flight. Per the stability rule, promotion happens in
  the same PR that freezes the verified surface (`stable.txt` +
  `openapi.foundation.json` + this changelog, together).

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

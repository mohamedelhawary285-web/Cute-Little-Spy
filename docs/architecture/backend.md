# Backend Architecture

**Version:** 1.0 · **Date:** 2026-12-02 · FastAPI + Python 3.15 (fallback 3.14).
Decisions: D10, D18, D19.

## 1. Layout

```
packages/py-core/        domain models (Pydantic v2), repositories, services, llm/
apps/api/                FastAPI: routers, dependencies, middleware  → py-core
apps/worker/             pgmq consumer → job handlers               → py-core
packages/api-client/     TypeScript client generated from OpenAPI (consumed by apps/web)
```

Business rules live in `py-core/services`. Routers validate, authorize and delegate; they contain
no business logic. The worker imports the same services, so a rule cannot differ between an HTTP
request and a background job.

## 2. Database access

- SQLAlchemy 2 (async) + asyncpg through Supavisor in transaction mode.
- The API connects as **`api_user`**, a least-privilege role that may only `SET ROLE authenticated`
  (D18). It is not `postgres` and holds no `BYPASSRLS`.
- Each request opens one transaction and sets, with `set local`, the role and the verified claims:

```sql
set local role authenticated;
set local request.jwt.claims = '{"sub":"<user-uuid>","role":"authenticated"}';
```

  so every statement is filtered by RLS. The claims blob carries identity only — no membership,
  no role, no tenant (D19).
- **Two Supavisor transaction-mode consequences belong in the scaffold, not in a later debugging
  session:** asyncpg's prepared-statement cache must be disabled (`statement_cache_size=0`), and
  every `set` must be `set local` or `set_config(..., true)` so it dies with the transaction instead
  of leaking to the next borrower of a pooled connection (`design/p0-core-schema.md` §9).
- The **service role** is used only by the worker and by `/platform/*` endpoints, plus the single
  invitation function described in `invitations.md` §3. Every service-role write is audited.
- Reads for the caller never bypass RLS "for performance". Aggregations that need more are
  precomputed by the worker into `analysis_snapshots`, which is itself tenant-scoped.

## 3. Request pipeline

```
middleware: request_id → structured log context → rate limit
  → current_user()      verify JWT against Supabase JWKS (asymmetric); identity only
  → active_tenant()     read X-Tenant-Id, look up memberships in the DB, check tenant status
  → require_role(...)   role gate from the permission matrix
  → require_scope(...)  Field Supervisor region/store scope for the target entity
  → handler             → service → repository (RLS-scoped session)
```

`active_tenant()` returns a `TenantContext(tenant_id, role, assignments)` built from the database
on every request. An in-process cache of at most 30 s is allowed, invalidated on membership,
assignment and tenant-status writes, and bypassed for approval and platform checks.

## 4. Conventions

| Concern | Decision |
|---|---|
| Contract | OpenAPI 3.1 is the source of truth; `packages/api-client` is generated, never hand-edited |
| Errors | RFC 9457 `application/problem+json`, stable `type` slugs (`self_approval_forbidden`, `out_of_scope`, `invalid_transition`, `tenant_suspended`) |
| Pagination | cursor-based, `limit` ≤ 200 |
| Idempotency | `Idempotency-Key` on uploads-complete, invitation accept, export create, AI chat send. **Replay protection needs the `idempotency_keys` table, which arrives in P2** (`database.md` §7). In P0 and P1 the header is **accepted and ignored**, which is safe because invitation acceptance is idempotent by construction — row lock, `accepted_at`, and the unique `(tenant_id, user_id)` membership key — proven by the pgTAP concurrency test. It must not be left ignored once uploads-complete ships, where a replay genuinely duplicates work |
| Rate limits | auth and invitation endpoints per IP and per email; upload-complete and AI endpoints per tenant; AI additionally capped by `tenant_ai_settings` monthly token cap |
| Logging | JSON with `request_id`, `tenant_id`, `user_id`, `route`, `duration_ms`. Never tokens, keys, raw file contents or AI prompts containing tenant data |
| Time and money | UTC in the database; amounts as `numeric(14,2)` with an explicit currency column; no floats |
| Contract stability | Each endpoint is tagged `draft` or `stable`. The frontend integrates only against `stable` (see `../implementation-plan.md` §4) |

## 5. Worker

One container, several queue consumers, concurrency per queue.

| Job | Queue | Does |
|---|---|---|
| `parse_spreadsheet` | `q_parse` | profile columns, build preview, wait for mapping |
| `import_mapped_rows` | `q_parse` | insert rows as `submitted` (never `approved`) |
| `parse_pdf` | `q_parse` | text per page + page images for scanned pages → enqueue extraction |
| `process_image` | `q_parse` | EXIF GPS, thumbnails, nearest-store match within 150 m |
| `ai_extract` | `q_ai` | structured extraction per dimension with confidence and source locator |
| `ai_summarize` | `q_ai` | bilingual document summary |
| `ai_insight` | `q_ai` | SWOT and recommendations from aggregated approved facts, with citations |
| `compute_analysis` | `q_analysis` | comparison and dashboard aggregates → `analysis_snapshots` |
| `render_export` | `q_export` | Playwright Chromium renders the print route → PDF; CSV/XLSX streamed |
| `aggregate_usage` | cron | nightly `usage_monthly` rollup |

Every job: at-least-once delivery, idempotent by `(job_type, payload_hash)`, 3 attempts with
backoff, then dead-letter with the error surfaced on the `jobs` row and in the UI. Jobs run with
the service role and therefore pass `tenant_id` explicitly to every query; a job that derives
`tenant_id` from its payload validates it against the parent entity first.

## 6. Testing

| Layer | Target |
|---|---|
| Unit (pytest) | ≥ 80 % lines on `py-core/services` and `domain` |
| Integration | every endpoint against a local Supabase with real RLS: happy path, validation, 403 per role |
| Cross-tenant | generated over the route table: tenant-A token against tenant-B ids → 403/404 |
| Scope | Field Supervisor in/out of assigned scope per field endpoint |
| Lifecycle | the transition matrix in `data-lifecycle.md` §7 |
| Contract | Schemathesis over OpenAPI: no 5xx, responses match schema |
| Parsers | golden files from the product owner's samples |
| AI | eval harness with recorded responses in CI; nightly live run |
| Load | k6 on staging with the scale seed |

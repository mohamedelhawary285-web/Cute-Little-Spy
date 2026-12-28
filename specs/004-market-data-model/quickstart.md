# Quickstart & Validation — Market Data Model (spec 004)

**Feature**: `004-market-data-model` · **Plan**: [plan.md](./plan.md)

How to prove this feature works end to end, from an empty database. This is a validation guide, not an
implementation guide — DDL lives in the migrations, endpoint bodies in `apps/api`, and the detailed
shapes in [`data-model.md`](./data-model.md) and [`contracts/`](./contracts/).

## Prerequisites

- The spec `001` foundation applied (tenants, memberships, regions, RLS helpers, `audit.write`, the
  `api_user` connection role, the pgTAP harness in `supabase/tests/000_setup.sql`).
- Local Supabase stack (Postgres 17 with **PostGIS** enabled) via `supabase start`.
- Python toolchain (`uv`) for the API tests; `supabase` CLI for migrations and pgTAP.

## Setup (empty → full)

```bash
# Apply every migration (foundation + this spec's market-data set) and seed
supabase db reset

# Run the full pgTAP suite (foundation + market-data)
supabase test db
```

Expected: `db:reset` applies all migrations in order with no error (M1 `app.review_state` type before
any table that uses it), and `db:test` is green.

## Validation scenarios

Each maps to a user story / FR in [`spec.md`](./spec.md). Run them as pgTAP (schema/RLS) and pytest
(API) — see [`contracts/`](./contracts/) for the exact surface.

### V1 — Tenant isolation on every dimension (US7 sc.4, FR-002/003)
Seed two tenants, each with a row in every one of the eleven dimensions � company, product, price, feature, market-share, revenue, review, messaging, headcount, location, store-image � so both tenants are populated across the full surface before any cross-tenant read is asserted.
A user from tenant B requests a price owned by tenant A by id. **Expected**: `not_found` 404, byte-identical to an unknown id; listing returns only B's
rows. pgTAP asserts the same at the data layer for all eleven dimensions × five roles.

### V2 — `tenant_id` immutable (US7 sc.5, FR-001)
`UPDATE <dimension> SET tenant_id = <other>` on each table. **Expected**: refused by
`app.tg_tenant_id_immutable()`.

### V3 — Provenance shape (US7 sc.1–3, SC-001)
Insert a manual price. **Expected**: `method='manual'`, `source_upload_id` null. (The `mapped`/`ai`
rows — scenarios 2–3 — are validated once spec `006` provides `uploads`; within `004` only the manual
path is populated.)

### V4 — No `approved` on insert (US8 sc.1, FR-006)
`POST /{dimension}` with no `review_state` → row created at `draft`. `POST` or `PATCH` trying to set
`review_state` to `submitted`/`approved`/anything → `review_state_not_writable` 422. **Expected**: no
client path yields a non-`draft` row.

### V5 — Write access by role (FR-008)
As Viewer and as Field Supervisor, attempt `POST`/`PATCH`/`DELETE` on each dimension. **Expected**: all
refused (read-only). As Owner/Admin/Analyst, the same writes succeed within the tenant.
**Amended by ADR 0020:** this holds for a Field Supervisor with no assignment. Assign them a region
with "Can submit": a branch, branch picture, offer or market share there is stored as `submitted`, and
the same record for another region answers `out_of_scope` 403.

### V6 — `market_share` exactly one subject (FR-009)
Insert `market_share` with zero subjects set, then with two set. **Expected**: both refused
(`market_share_subject_invalid` 422 / CHECK). Exactly one set succeeds and the subject FK is
tenant-matched (a subject in another tenant → `cross_tenant_reference` 422).

### V7 — Own-company uniqueness (clarification 2026-12-03)
Create a second `companies` row with `kind='own'` for the same tenant. **Expected**:
`own_company_exists` 409.

### V8 — Audit on every change (FR-007, SC-007)
Create, edit, then delete a product. **Expected**: exactly three `audit_log` rows for the acting
tenant/actor, each in the same transaction as its change; no change without its row.

Rollback case (transactional coupling, FR-007 / SC-007): force an `audit.write` to fail during a product create � for example, use an `action` outside the closed audit-action registry so `audit.write` raises. Verify the product insert is rolled back too: no product row and no audit row remain. The existing three-change, three-row check alone does not establish that the change and its audit row commit together.


### V9 — Original-currency fidelity (FR-005, SC-006)
Insert a price in `EUR` for a tenant whose base is `SAR`. **Expected**: the row stores `EUR` and the
entered amount unchanged; no base-currency amount is stored (the conversion view is spec `005`+).

### V10 — Locations geometry (clarification 2026-12-07)
Insert a `location` with coordinates and one without. **Expected**: `geom` populated / null
respectively; a GiST index exists on `geom`; a nearest-store query (spec `006`/`008`) can run against
populated rows and skips null-geom rows.

## Done / Definition of Done for this spec

- `supabase db reset && supabase test db` green from empty.
- pgTAP proves V1–V3, V6–V10 at the data layer; pytest proves V1, V4, V5, V6, V7, V8 at the API (including V6/V7 HTTP 422/409 error mappings).
- `/speckit-converge` reports no unbuilt work; the market-data endpoints are tagged and (post-pgTAP)
  promotable to `stable` in the OpenAPI document.

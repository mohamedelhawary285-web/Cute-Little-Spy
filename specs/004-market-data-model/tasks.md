---

description: "Task list for 004-market-data-model"
---

# Tasks: Market Data Model and Provenance

**Input**: Design documents from `/specs/004-market-data-model/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md),
[data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: **Required.** Constitution 1.4.0 Principle III makes tests-with-or-before-code a gate, and
Principle IX requires a failing test before any security-relevant path is written. Every pgTAP/pytest
task below is written and **failing** before the task that makes it pass.

**Authorship (Principle IX / D44).** Migrations, RLS policies, security-definer functions and **the
whole pgTAP suite** are **Claude Code**, never delegated. Dimension CRUD router/service bodies behind
this contract and schema go to **Qwen Code**; pytest bodies and fixtures to **Nemotron 3.5 Super VL**.
Each is marked below. One writer per layer, each in its own worktree.

**Foundation dependency.** Spec `001` (tenants, memberships, regions, RLS helpers `app.is_member` /
`app.has_role` / `app.is_platform_admin`, `audit.write`, the four generic trigger functions, the
pgTAP harness `supabase/tests/000_setup.sql`, the `api_user` role) MUST be applied first. All
market-data migrations are **forward-only, after** the foundation set; exact numeric prefixes are
assigned when each file is created and MUST sort after the highest foundation migration
(`scripts/check_migrations.py` enforces this).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel — different files, no dependency on an incomplete task
- **[Story]**: US7 … US8, mapping to the user stories in `spec.md`
- Exact file paths are in every task

---

## Phase 1: Setup (shared infrastructure)

**Purpose**: prerequisites and shared registries both stories depend on.

- [x] T001 Verify prerequisites and fail loudly if absent: the foundation migrations apply, **PostGIS is enabled** in the local/dev stack (needed by `locations.geom`), and the pgTAP harness `supabase/tests/000_setup.sql` loads. (Claude Code)
- [x] T002 [P] Extend the closed audit-action registry in `packages/py-core/domain/audit_actions.py` with `market_data.created`, `market_data.updated`, `market_data.deleted` (used by FR-007 audit wiring). (Qwen Code)
- [x] T003 [P] Extend the problem registry and SQLSTATE→slug map in `apps/api/src/api/problems.py` with `review_state_not_writable` (P0009→422), `provenance_method_not_yet_supported` (P0010→422), `market_share_subject_invalid` (23514→422), `own_company_exists` (23505→409), `cross_tenant_reference` (23503→422), `company_in_use` (409), per `contracts/sql-interface.md` §8 and `contracts/http-api.md`. **Update the mapping logic so `own_company_exists` and `market_share_subject_invalid` are selected using the constraint identity or operation context, not SQLSTATE alone**, while preserving the existing mappings for unrelated `23505` and `23514` errors (duplicate product SKUs and invalid review ratings). (Qwen Code)

**Checkpoint**: prerequisites confirmed; shared registries extended.

---

## Phase 2: Foundational (blocking prerequisites)

**Purpose**: the complete market-data schema both stories stand on. Every migration follows Principle
III: **write the pgTAP assertions first, run them, see them fail, then write the DDL.** The nine house
rules of `data-model.md` §1 and the shared provenance block of `data-model.md` §2 apply to every table
and are not restated per task. **Every table migration in this phase attaches all four triggers** —
`app.tg_tenant_id_immutable()`, `app.tg_set_updated_at()`, `app.tg_review_state_draft_only()` and
`app.tg_method_manual_only()` (T004) — as `BEFORE INSERT OR UPDATE` / `BEFORE UPDATE` as each
requires; T006 spells the pattern out and T008–T018 follow it. **The per-table audit trigger (FR-007)
is Phase-2 work too**: every table migration attaches the trigger that writes exactly one audit row per
INSERT/UPDATE/DELETE in the same transaction (`contracts/sql-interface.md` §6), so the sole audit writer
exists before either story starts and neither story has to create it — and T041's pgTAP is written and
failing **before** the first table migration (T006) attaches that trigger, covering direct writes and
the rollback of a change whose audit row fails to write. **All tasks in this phase are Claude Code, never delegated.**

**⚠️ CRITICAL**: no user story work begins until this phase is complete.

- [x] T025 [P] [US8] pgTAP `supabase/tests/300_review_state_draft_only.sql`: an insert or update setting `review_state` to any non-`draft` value is refused by the guard (`P0009`); the column is absent from client write grants (FR-006). (Claude Code) — **Ticked 2026-12-14 on evidence:** delivered, then rewritten by spec 005 T008 when 0030 replaced the draft-only guard. The file now asserts what spec 004 still owns: the grant layer, the default, and `fx_rates` keeping `P0009`. Green in local pgTAP
- [x] T041 [P] [US8] pgTAP (write first, FAIL) `supabase/tests/310_market_data_audit.sql`: on every market-data table, a direct INSERT/UPDATE/DELETE by an authorized role (Owner/Admin/Analyst — not the API) writes **exactly one** `audit_log` row in the same transaction, and when the audit row write fails the data change **rolls back** — no committed change without its audit row and no audit row without its change (FR-007; `contracts/sql-interface.md` §6). Written and failing before the first Phase-2 migration (T006) attaches the per-table audit trigger; re-run green after each migration lands. (Claude Code) — **Ticked 2026-12-14 on evidence:** `supabase/tests/310_market_data_audit.sql`, 41 assertions — exactly one audit row per INSERT/UPDATE/DELETE, plus the rollback when the audit write fails (`:177-193`). Green in local pgTAP
- [x] T004 Migration M1 `supabase/migrations/*_market_data_enums.sql`: the `app.review_state` enum **type** (seven values per `data-model.md` §3) and **both** shared guard functions — `app.tg_review_state_draft_only()` raising `P0009` unless the new `review_state` is `draft`, and `app.tg_method_manual_only()` raising `P0010` `provenance_method_not_yet_supported` unless `method = 'manual'` (`contracts/sql-interface.md` §1/§5; `data-model.md` §2; FR-006). The method guard is what keeps unverifiable `mapped`/`ai` provenance out of the tables while `uploads` does not exist; it needs no `uploads` FK and is dropped by the spec `006` migration that adds one
- [x] T005 [P] pgTAP (write first, FAIL) `supabase/tests/210_companies.sql`: four-policy RLS, `tenant_id` immutability, the provenance block, and the partial-unique own-company rule — cites `data-model.md` §4.1 (`companies.kind`, `companies.name`, `companies.country`) and §2
- [x] T006 Migration M2 `supabase/migrations/*_market_data_companies.sql`: `companies` with its four policies, column grants excluding `review_state`, the four triggers (tenant-id-immutable, set-updated-at, review-state-draft-only, **method-manual-only**), and partial unique `(tenant_id) WHERE kind='own'` — fields per `data-model.md` §4.1: `companies.kind` (own|competitor), `companies.name`, `companies.country` (`^[A-Z]{2}$`), `companies.website`, `companies.notes`
- [x] T007 [P] pgTAP (write first, FAIL) `supabase/tests/220_products.sql`: RLS, immutability, composite FK to `companies`, SKU uniqueness — cites `data-model.md` §4.2 (`products.company_id`, `products.sku`, `products.name`, `products.category`) and §4.3 (`features.product_id`, `features.name`)
- [x] T008 Migration M3 `supabase/migrations/*_market_data_products.sql`: `products` and `features` with policies/grants/triggers — `products` composite FK `(tenant_id, company_id)→companies`, unique `(tenant_id, company_id, sku)`; `features` composite FK `(tenant_id, product_id)→products` — fields per `data-model.md` §4.2 and §4.3
- [x] T009 [P] pgTAP (write first, FAIL) `supabase/tests/230_pricing.sql`: RLS, immutability, composite FKs, currency and amount constraints — cites `data-model.md` §4.4 (`prices.amount`, `prices.currency`, `prices.effective_from`) and §4.6 (`revenue.amount`, `revenue.currency`, `revenue.period`)
- [x] T010 Migration M4 `supabase/migrations/*_market_data_pricing.sql`: `prices` and `revenue` with policies/grants/triggers and composite FK `(tenant_id, product_id)→products` — fields per `data-model.md` §4.4 (`prices.amount numeric` unconstrained with scale/digit CHECKs, `prices.currency char(3)` `^[A-Z]{3}$`, `prices.effective_from`) and §4.6 (`revenue.*`); no pre-converted base amount (FR-005)
- [x] T011 [P] pgTAP (write first, FAIL) `supabase/tests/240_signals.sql`: RLS, immutability, the **market_share exactly-one-subject** CHECK and its three tenant-matched subject FKs, rating/count bounds — cites `data-model.md` §4.5 (`market_share.value`, `market_share.period`, `market_share.subject_company_id`, `market_share.subject_product_id`, `market_share.subject_region_id`), §4.7 (`reviews.rating`), §4.8 (`messaging.channel`, `messaging.content`), §4.9 (`headcount.count`, `headcount.as_of`)
- [x] T012 Migration M5 `supabase/migrations/*_market_data_signals.sql`: `market_share`, `reviews`, `messaging`, `headcount` with policies/grants/triggers — `market_share` three nullable composite subject FKs to `companies`/`products`/`regions` plus PostgreSQL `num_nonnulls(subject_company_id, subject_product_id, subject_region_id) = 1` CHECK (FR-009) and `value BETWEEN 0 AND 1`; `reviews.rating` 1–5; `headcount.count>=0` — fields per `data-model.md` §4.5/§4.7/§4.8/§4.9 (FR-009)
- [x] T013 [P] pgTAP (write first, FAIL) `supabase/tests/250_fx_rates.sql`: RLS, immutability, unique `(tenant_id, currency, valid_from)`, `rate_to_base>0`, and the base-currency anchor (a row with `currency = tenants.base_currency` must have `rate_to_base = 1`) — cites `data-model.md` §4.12 (`fx_rates.currency`, `fx_rates.rate_to_base`, `fx_rates.valid_from`)
- [x] T014 Migration M6 `supabase/migrations/*_market_data_fx_rates.sql`: `fx_rates` with policies/grants/triggers, unique `(tenant_id, currency, valid_from)`, and a trigger enforcing `rate_to_base = 1` when `currency = tenants.base_currency` — fields per `data-model.md` §4.12. **Inspect the foundation's tenant base-currency update rules: ensure the invariant that a tenant's base-currency rate equals 1 remains valid when the base currency changes; if updates are allowed without coordinated validation, account for existing rates during the change, while preserving any immutability or validation safeguards already in place.**
- [x] T015 [P] pgTAP (write first, FAIL) `supabase/tests/260_locations.sql`: RLS, immutability, composite FK to `regions`, the GiST index on `geom`, country format — cites `data-model.md` §4.10 (`locations.region_id`, `locations.name`, `locations.country`, `locations.geom`)
- [x] T016 Migration M7 `supabase/migrations/*_market_data_locations.sql`: `locations` with policies/grants/triggers, composite FK `(tenant_id, region_id)→regions`, `geom geography(Point,4326)` and its GiST index — fields per `data-model.md` §4.10 (`research.md` R2). The `user_assignments`→`locations` composite FK and the drop of the P0 `CHECK (location_id IS NULL)` are **deferred to spec `006`** (D40), not added here. (Claude Code)
- [x] T017 [P] pgTAP (write first, FAIL) `supabase/tests/270_store_images.sql`: RLS, immutability, composite FK to `products` — cites `data-model.md` §4.11 (`store_images.url`, `store_images.alt_text`, `store_images.product_id`)
- [x] T018 Migration M8 `supabase/migrations/*_market_data_store_images.sql`: `store_images` with policies/grants/triggers and composite FK `(tenant_id, product_id)→products` — fields per `data-model.md` §4.11
- [x] T019 Update `supabase/tests/020_rls_coverage.sql` expectations so the catalogue guard still passes with the new tenant-owned tables (every new table has RLS + four policies; none joins the untenanted allow-list) — **verified: no change needed; the guard passes unchanged over all twelve new tables**

**Checkpoint**: the whole market-data schema exists; `pnpm db:reset` applies clean from empty and every per-table pgTAP (T005–T018, plus T025 and T041) is green. User stories can begin.

---

## Phase 3: User Story 7 — Every number traces to its source (Priority: P1) 🎯 MVP

**Goal**: an Analyst can see where every record came from, and no tenant can read, write, or detect
another tenant's rows. (Proven at the data layer across every dimension.)

**Independent Test**: build two tenants with companies → products → prices; confirm every row carries
its provenance, `method='manual'` rows carry a null `source_upload_id`, and a tenant-B member reaches
zero tenant-A rows by id or by listing. **All Claude Code (pgTAP).**

### Tests for User Story 7 (write first, confirm failing)

Principle III applies across the phase boundary: each of T020–T023 is **written, run and recorded as
failing before the Phase-2 migration that implements the rule it asserts** — isolation and immutability
before T006, the composite-FK sweep before T008/T012/T016, the provenance sweep before T004/T006 — exactly
as T025 already sits inside Phase 2. They remain listed here because T024 re-runs all four once the schema
exists; that post-implementation run is the US7 gate, and the earlier failing run is its evidence.

- [x] T020 [P] [US7] pgTAP `supabase/tests/280_market_data_isolation.sql`: table-driven over every market-data table × all five roles — a member of tenant A cannot select/insert/update/delete a tenant-B row, and a lookup by id is indistinguishable from "does not exist" (FR-002, FR-003; US7 sc.4; `data-model.md` §8)
- [x] T021 [P] [US7] pgTAP `supabase/tests/285_market_data_immutability.sql`: `update … set tenant_id = <other>` fails on every market-data table (FR-001; US7 sc.5)
- [x] T022 [P] [US7] pgTAP `supabase/tests/290_market_data_composite_fk.sql`: a product under another tenant's company, a price under another tenant's product, a `market_share` subject in another tenant, and a location under another tenant's region all fail (FR-004)
- [x] T023 [P] [US7] pgTAP `supabase/tests/295_market_data_provenance.sql`: every row carries `method`; a `method='manual'` write succeeds with a null `source_upload_id`; `method='mapped'` and `method='ai'` writes are **refused** by `app.tg_method_manual_only()` with `P0010` `provenance_method_not_yet_supported` on every market-data table (so no unverifiable provenance can land before spec `006`); the CHECKs that `method='ai'` ⇒ `confidence` non-null and `0 ≤ confidence ≤ 1` are asserted as constraint definitions, since no `ai` row is writable yet (SC-001; US7 sc.1–3; `data-model.md` §2; `contracts/sql-interface.md` §5)

### Implementation for User Story 7

- [x] T024 [US7] Confirm the Phase-2 schema satisfies T020–T023 — **confirmed 2026-12-09: full pgTAP suite green, 25 files / 381 tests; database-level auditing confirmed by `310_market_data_audit.sql` before this checkpoint (an authorized client cannot commit a direct write without its audit row in the same transaction, and the change rolls back if the audit write fails)**. (Claude Code)

**Checkpoint**: traceability and isolation are proven for every dimension at the data store. This is the MVP: nothing else matters if it fails. **Verify that database-level auditing is implemented and confirmed before T024 completes: confirm an authorized client cannot commit a direct market-data write without an audit row in the same transaction. Do not leave this remediation solely to the later T032 investigation.** Record the finding; if a gap is identified, create a forward-only migration to add audit coverage.

---

## Phase 4: User Story 8 — Manual add, edit and delete for every dimension (Priority: P1)

**Goal**: an Analyst can create, edit and delete records for any dimension through the API; every
record enters at `draft` and can never be created `approved`; every change is audited; writes are
limited to Owner/Admin/Analyst.

**Independent Test**: for each dimension, create a row via the API as an Analyst and confirm it lands
at `draft`; any attempt to set another state is rejected; a Viewer/Field-Supervisor write is refused;
each change leaves exactly one audit row.

### Tests for User Story 8 (write first, confirm failing)

- [x] T026 [P] [US8] pytest `apps/api/tests/test_market_data_crud.py`: `POST /{dimension}` creates at `review_state='draft'`; a body setting `review_state` → `review_state_not_writable` 422; `GET`/`PATCH`/`DELETE` round-trip (FR-006; US8 sc.1; `contracts/http-api.md`). (Nemotron) — **Done 2026-12-14 (Wave 2):** `apps/api/tests/integration/test_market_data_crud.py` (82): draft on create, `review_state` in POST/PATCH → `review_state_not_writable`, round-trip, byte-identical `not_found` for unknown/other-tenant ids, cursor paging, every T042 filter. Gate on branch `004-wave2-market-data`: `db:verify` 61 files / 973 pgTAP PASS; `pytest apps/api` 1324 passed / 4 skipped.
- [x] T027 [P] [US8] pytest `apps/api/tests/test_market_data_roles.py`: Viewer and Field Supervisor are refused create/edit/delete on every dimension; Owner/Admin/Analyst succeed within the tenant (FR-008; SC-008). (Nemotron) — **Done 2026-12-14 (Wave 2):** `test_market_data_roles.py` (120): Viewer/Field Supervisor 403 on every write to all 12 resources with no row and no audit row; Owner/Admin/Analyst succeed; all five roles read. Gate on branch `004-wave2-market-data`: `db:verify` 61 files / 973 pgTAP PASS; `pytest apps/api` 1324 passed / 4 skipped.
- [x] T028 [P] [US8] pytest `apps/api/tests/test_market_data_audit.py`: create, edit and delete each produce exactly one `audit_log` row in the same transaction; no change commits without its row (FR-007; SC-007). (Nemotron) — **Done 2026-12-14 (Wave 2):** `test_market_data_audit.py` (24): exactly one `market_data.created|updated|deleted` row per write, same transaction (timestamps equal); refused writes leave neither. Gate on branch `004-wave2-market-data`: `db:verify` 61 files / 973 pgTAP PASS; `pytest apps/api` 1324 passed / 4 skipped.
- [x] T029 [P] [US8] pytest `apps/api/tests/test_market_data_constraints.py`: a `market_share` with zero or multiple subjects → `market_share_subject_invalid` 422; a subject in another tenant → `cross_tenant_reference` 422; a second `kind='own'` company → `own_company_exists` 409; deleting a company with products → `company_in_use` 409 (FR-009, clarifications). (Nemotron) — **Done 2026-12-14 (Wave 2):** `test_market_data_constraints.py` (57): `market_share_subject_invalid`, `cross_tenant_reference`, `own_company_exists`, `company_in_use`, `duplicate_sku`, `duplicate_fx_rate`, `provenance_method_not_yet_supported`, amount precision. Gate on branch `004-wave2-market-data`: `db:verify` 61 files / 973 pgTAP PASS; `pytest apps/api` 1324 passed / 4 skipped.

### Implementation for User Story 8

- [x] T030 [P] [US8] `packages/py-core/domain/market_data.py`: the dimension registry and the `method` / `review_state` value objects — cites `data-model.md` §2 (`method`, `review_state`, `confidence`, `source_upload_id`, `source_locator`) and §3. (Qwen Code) — **Done 2026-12-14 (Wave 2):** `packages/py-core/src/py_core/domain/market_data.py`: dimension registry, review states, methods, `amount_fits`; unit tests `apps/api/tests/unit/test_market_data_core.py`.
- [x] T031 [P] [US8] `packages/py-core/repositories/market_data.py`: tenant-scoped repositories for every dimension, extending `repositories/base.py` (spec `001`) so a cross-tenant id returns zero rows through one `not_found` path — cites `data-model.md` §5. (Qwen Code) — **Done 2026-12-14 (Wave 2):** `packages/py-core/src/py_core/repositories/market_data.py`: one `TenantRepository` per table; zero-row UPDATE/DELETE → `RecordNotFound`; locations longitude-first.
- [x] T032 [US8] `packages/py-core/services/market_data_service.py`: Reconcile with T024 so one authoritative audit mechanism records exactly one row per write, whether made through the API or directly by an authorized client. The database-level audit trigger on each market-data table is the **sole audit writer** (one `audit.write` row per INSERT/UPDATE/DELETE in the same transaction). The service write path leaves `review_state` at its `draft` default and MUST **not** name `review_state` in the generated INSERT/UPDATE: T006 withholds that column from the client write grants, so naming it would fail for the Analyst's role and break CRUD. The column default plus `app.tg_review_state_draft_only()` are what make `draft` the only reachable state — assert that, rather than writing the value. The path must also **not** call `audit.write` — it relies entirely on the trigger, avoiding duplicate rows. Verify both the API write path and direct client writes produce exactly one audit row per change. Cites `data-model.md` §5, `contracts/sql-interface.md` §6, FR-007. (Qwen Code; depends on T030, T031) — **Done 2026-12-14 (Wave 2):** `packages/py-core/src/py_core/services/market_data_service.py`: never calls `audit.write` and never names `review_state` (trigger is sole audit writer; T028 proves one row per write); FX writes `set_config('app.expected_base_currency', …, true)` for migration 0055.
- [x] T033 [US8] `apps/api/src/api/routers/companies.py`: `GET`/`POST`/`PATCH`/`DELETE /companies` per `contracts/http-api.md`, mapping `own_company_exists` 409 and `company_in_use` 409, gated through `require_role` (Owner/Admin/Analyst write). (Qwen Code; depends on T032) — **Done 2026-12-14 (Wave 2):** `apps/api/src/api/routers/companies.py`: five routes, `own_company_exists`/`company_in_use` from the DB constraints (T029).
- [x] T034 [US8] `apps/api/src/api/routers/records.py`: generic CRUD for the eleven dimensions plus `fx-rates` per `contracts/http-api.md`, leaving `review_state` at its `draft` default (never naming the column in the write — see T032) and mapping the new problem slugs, gated through `require_role`. (Qwen Code; depends on T032) — **Done 2026-12-14 (Wave 2):** `apps/api/src/api/routers/records.py`: `register_crud` registers one concrete path per dimension; prices/locations writes added, their reads gain the C18 opt-in `review_state` (`test_market_data_drafts.py`, 10).
- [x] T035 [US8] Register the new companies/dimension/fx endpoints in `contracts/openapi` as **draft**; after T020–T029 are green, promote them to **stable** per `contracts/README.md`'s stability rule. (Claude Code — contract owner) — **Registration half done 2026-12-14 (Wave 2):** 56 operations registered as `draft` in `contracts/openapi.foundation.json` (88 total; CHANGELOG entry). **Promotion to `stable` left open** for the Wave 5 contract freeze, which promotes across specs 001/004/005/010 at once. — **Ticked 2026-12-17 on evidence:** all 60 market-data operations are `@contract("stable")` (`records.py` registration, `market_data.py` reads), present in `contracts/stable.txt`, absent from `not_implemented.txt`; snapshot and client regenerated, `test_contract.py` 7 passed.

**Checkpoint**: both P1 stories pass independently; the market-data surface is CRUD-complete and audited.

---

## Phase 5: Polish & cross-cutting concerns

- [x] T036 [P] Walk `quickstart.md` V1–V10 end to end against a fresh `pnpm db:reset` and record the results — **Ticked 2026-12-17 on evidence: walked against a fresh `pnpm db:reset` + `pnpm db:provision`** (a scripted session through the ROUTES, in-process app, two tenants built for the walk with a row in every dimension). **V1 PASS** 12 resources populated in both tenants; a tenant-A analyst's read of each tenant-B id is 404 byte-identical to an unknown id and every list returns A's rows only; **V2 PASS** `UPDATE ... SET tenant_id` refused by the immutability trigger on all 12 tables; **V3 PASS** a manual price is `method='manual'`, `source_upload_id` null (the mapped/AI arms are spec 006's, as the scenario states); **V4 PASS** 11 dimension creates all `draft`; POST with `review_state: approved` and PATCH with `submitted` both 422 `review_state_not_writable`; **V5 PASS** Viewer and Field Supervisor: 72 writes (POST/PATCH/DELETE × 12) all 403; Owner/Admin/Analyst: 36 creates 201; **V6 PASS** zero and two subjects 422 `market_share_subject_invalid`, one 201, a tenant-B subject 422 `cross_tenant_reference`; **V7 PASS** a second own company 409 `own_company_exists`; **V8 PASS** create/edit/delete of a product = exactly `market_data.created/updated/deleted` by the acting analyst; rollback case: with every `audit_log` insert forced to fail (a `CHECK (false) NOT VALID` added inside the transaction), the product insert aborts on that constraint and leaves no row, while the same insert without the forced failure writes one audit row; **V9 PASS** a EUR price in a SAR tenant stores `EUR` and `12.3456` unchanged, no base-amount column; **V10 PASS** geom set with coordinates and null without, a GiST index on `geom`, and a nearest-store query returns the populated row and skips the null one. The walk script was throwaway and is not committed
- [x] T037 [P] Confirm pytest coverage ≥ 80% of lines on `packages/py-core/domain` and `packages/py-core/services` for the market-data code (Constitution III) — **Ticked 2026-12-17 on evidence:** `pytest-cov` added to the workspace dev group; `uv run pytest apps/api/tests/unit --cov=py_core.domain` = **98%** (195 statements, 4 missed); unit + members/ownership/market-data CRUD+roles/auth routes `--cov=py_core.services` = **82%** (138 statements, 25 missed). Both above 80%.
- [x] T038 Run `scripts/check_migrations.py --base origin/main` and confirm the new migrations are forward-only (sort after the foundation set) and `pnpm db:reset && pnpm db:test` is green from empty — **Ticked 2026-12-14 on evidence:** `scripts/check_migrations.py --base origin/main` → *OK, 48 migrations, forward-only*; CI on `main` @ `17647ee` green (`supabase db reset` + pgTAP from empty); local `pnpm db:test` 43 files / 679 tests PASS
- [x] T039 [P] Run Schemathesis over the now-`stable` market-data endpoints from `apps/api/tests/test_contract.py`: no 5xx, every response matches the schema (depends on T035) — **Ticked 2026-12-17 on evidence:** the shared Schemathesis sweep (`test_schemathesis_over_the_stable_operations`) covers every stable market-data operation: no 5xx and schema-valid documented responses; 7 contract tests pass.
- [x] T040 Run the Supabase advisors against the dev project for the new objects and file the output with the gate record — zero errors **Run 2026-12-21 (LCCS): not satisfiable yet.** Dev has no migrations applied, so none of this spec's objects exist there; the advisors returned 0 errors over an empty schema, which is not evidence for them. Re-run after the migrations are applied. Record: `docs/phase-0-execution-checklist.md` §2.6, *Hosted dev verification record — 21 Dec 2026*. **Done 2026-12-21:** with `0001`–`0056` on dev, the advisors return **0 errors** — none on this spec's objects (`companies`, `products`, `features`, `prices`, `revenue`, `market_share`, `reviews`, `messaging`, `headcount`, `fx_rates`, `locations`, `store_images`, all `rls_enabled`); the only INFO findings on them are unused indexes and three unindexed composite FKs on `market_share` (company, product, region), expected on an empty database. Filed in `docs/phase-0-execution-checklist.md` §2.6, *Hosted dev re-run — 21 Dec 2026*.
- [x] T042 Define the **filter parameters** for `GET /{dimension}` in `contracts/http-api.md` §Dimensions — the contract says dimensions are "filterable & paginated" but names **no** parameter, so no client can be written against it. **Raised 2026-12-12 as residual 2 of conflict C15** (`docs/open-items.md`), which settled the *shape* of this surface (flat, narrowed by `?company_id=`) but not what else it accepts. `company_id` is settled and needs only to be written down. **The period window is the real work**, because the eleven dimensions carry different date columns and one parameter name cannot cover them: `prices.effective_from` (a date), `market_share.period` (text, e.g. `2026-Q1`), `fx_rates` by its own effective date, and `features` / `products` / `store_images` have no period at all. Spec `010`'s drill-through arrives with `period_start` + `granularity` (`month`/`quarter`/`year`), so this task must decide how those map — one shared `period_start`/`period_end` pair resolved per dimension, a per-dimension parameter name, or an explicit "no period filter" for the dimensions that lack one. **Consumer to satisfy:** `drill_through_target` in `packages/py-core/src/py_core/domain/analysis.py` already emits `company_id`, `period_start`, `granularity`, `region_id`, `product_category_id`, `project_id`; whatever this task names, that builder and its tests (`apps/api/tests/integration/test_drillthrough_counts.py`) must be reconciled to it. **Also blocks** spec `010` **T029** item (4), the per-company row-count half of SC-004, which cannot be asserted until this surface exists and is callable  **ID CORRECTED 13 Dec: minted as a second T041 and renumbered to T042.** T041 was already taken by the `[US8]` pgTAP audit task at `:67`, which four cross-references resolve to — `:60`, `:85`, `:182` and `:213`, the last of which defines MVP scope as “T001—T024 plus T025 and T041”. Renumbering the ORIGINAL would have silently changed what those four citations mean; renumbering this newcomer changes none of them. IDs are never reassigned (CLAUDE.md), so the duplicate is corrected in the direction that preserves every existing reference. **PARTIALLY DISCHARGED 13 Dec 2026 — `prices` and `locations` only; left UNTICKED because nine dimensions are still unspecified.** `contracts/http-api.md` §"Filter parameters" now names what those two accept and, as importantly, what they REFUSE: `prices` takes `company_id`/`period_start`/`granularity`, resolving the window through `app.analysis_period_bounds(tenant_id, granularity, period_start)`, and takes no `region_id`; `locations` takes `company_id`/`region_id`, expanding through `app.region_descendants`, and takes no period. That split is the answer to this task's central question for these two: **the period parameter is per-dimension, not shared**, because the presence count applies no period at all. `drill_through_target` needed NO reconciliation — it emits all six parameters uniformly, and a dimension ignoring the ones its own figure never applied is exactly what reproduces the count. Implemented in `apps/api/src/api/routers/market_data.py` and gated by spec 010 T029. — **FULLY DISCHARGED 2026-12-14 (Wave 2, user decision: parent ids only, no period):** `contracts/http-api.md` §"Filter parameters — the other nine dimensions" names each list's parameters; implemented in `records.py`, asserted per dimension in `test_market_data_crud.py` (each filter narrows; an undeclared parameter changes nothing).

---

## Dependencies & execution order

### Phase dependencies

- **Setup (Phase 1)**: T001 first; T002/T003 may run in parallel after it
- **Foundational (Phase 2)**: needs Setup — **blocks both user stories**. Within it, each `pgTAP → migration` pair is ordered (test before DDL); the pairs run in table order (companies → products → pricing/signals → fx → locations → store_images) because of composite-FK dependencies; T019 last
- **US7 (Phase 3)**: its four sweeps T020—T023 are **authored and run red before** the Phase-2 migration that implements each rule they assert (isolation and immutability before T006, the composite-FK sweep before T008/T012/T016, the provenance sweep before T004/T006), as the Phase 3 preamble sets out; Phase 3 itself still opens only once Phase 2 is complete, and T024 is the green rerun that gates the story. Writing a test early is not starting the phase.
- **US7 (Phase 3)** and **US8 (Phase 4)**: both need Phase 2 — including its per-table audit trigger, which US8's T028 and T032 assert and rely on, so that trigger must exist before US8 begins; **neither story depends on the other** and they may run on separate writers in separate worktrees
- **Polish (Phase 5)**: needs both stories

### User story dependencies

- **US7 (P1)**: independent — pure data-layer proofs over the Phase-2 schema
- **US8 (P1)**: independent — the CRUD surface over the same schema; its DB guard test (T025) is Claude Code, its API tests Nemotron, its bodies Qwen

### Within each story

Tests are written and **failing** first, then: domain → repositories → service → routers → contract promotion.

### Parallel opportunities

- T002 with T003 (Setup)
- Every `pgTAP (write-first)` task T005/T007/T009/T011/T013/T015/T017/T041 can be written in parallel (different files), each before its migration
- All US7 sweeps T020–T023 in parallel
- All US8 tests T025–T029 in parallel; domain T030 with repositories T031
- US7 and US8 on separate writers once Phase 2 is done

---

## Parallel example: Phase 2 pgTAP (write-first)

```bash
Task: "supabase/tests/210_companies.sql — RLS, immutability, own-company unique"
Task: "supabase/tests/220_products.sql — composite FK to companies, SKU unique"
Task: "supabase/tests/230_pricing.sql — currency/amount constraints"
Task: "supabase/tests/240_signals.sql — market_share exactly-one-subject + FKs"
Task: "supabase/tests/250_fx_rates.sql — (tenant_id,currency,valid_from) unique"
Task: "supabase/tests/260_locations.sql — composite FK to regions, geom GiST"
Task: "supabase/tests/270_store_images.sql — composite FK to products"
```

---

## Implementation strategy

### MVP first (User Story 7)

1. Phase 1 Setup — T001–T003
2. Phase 2 Foundational — T004–T019, **the whole schema**, each migration behind a failing pgTAP
3. Phase 3 US7 — T020–T024
4. **Stop and validate**: run the isolation/immutability/composite-FK/provenance sweeps across two tenants and five roles
5. Nothing else matters if a US7 sweep is red

MVP scope is therefore **T001—T024 plus T025 and T041**: both carry an `[US8]` label but both sit in Phase 2 and are written and failing **before** the Phase-2 migrations, so the review-state guard and the per-table audit trigger are MVP gates, not US8 extras. Still self-contained: no task in it depends on US8's API work.

### Incremental delivery

Phase 2 closes with pgTAP green from an empty database. US7 proves isolation and provenance; US8 adds
the audited manual CRUD surface. Later specs build on this: the review state machine and
`v_approved_*` (005), uploads/parsers and the `source_upload_id` FK (006), AI extraction (007), field
operations and the `observed` path (008), research-project narrowing (009).

---

## Notes

- **Test-first is structural** here (Principle III): each migration means write the pgTAP, run it, see
  it fail, then write the DDL. Security-relevant paths' tests exist before the work is delegated.
- `data-model.md` is the canonical source for every field constraint; tasks cite `Entity.field` rather
  than restating rules.
- Migrations are forward-only and sort after the foundation set; never edit an applied migration — a
  correction is a new file (`scripts/check_migrations.py`).
- [P] means different files and no dependency on an incomplete task.
- Commit after each task or logical group; stop at the US7 checkpoint to validate the MVP.


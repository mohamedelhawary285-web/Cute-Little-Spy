# SQL Interface — Market Data Model (spec 004)

The database contract the migrations MUST satisfy and the pgTAP suite MUST prove. Shapes are stated as
the interface, not as verbatim DDL; the migrations carry the exact text. All objects live in `public`
(tables) and reuse the `app` / `audit` helper schemas from spec `001`.

## 1. Enum type

```
CREATE TYPE app.review_state AS ENUM
  ('draft','submitted','under_review','correction_requested','resubmitted','approved','rejected');
```

Type only. No transition function, no `v_approved_*` view here (spec `005`).

## 2. Shared column contract (every dimension + companies)

Every table carries the §2 block of [`../data-model.md`](../data-model.md):
`tenant_id`, `review_state app.review_state NOT NULL DEFAULT 'draft'`, `method text NOT NULL`, `confidence numeric(3,2) NULL`, `source_upload_id uuid NULL`
(no FK yet), `source_locator text NULL`, `created_at`, `updated_at`.

Invariants (table CHECKs):
- `method = 'ai' ⇒ confidence IS NOT NULL`
- `method <> 'ai' ⇒ confidence IS NULL`
- `confidence IS NULL OR confidence BETWEEN 0 AND 1`
- `method = 'manual' ⇒ source_upload_id IS NULL`
- `method IN ('mapped','ai') ⇒ source_upload_id IS NOT NULL`

Guard (`app.tg_method_manual_only()`, see §5): within spec `004` only `method = 'manual'` is accepted;
`mapped` and `ai` are refused until spec `006` provides `uploads` and the composite FK.

## 3. Tables and key invariants

| Table | Own fields (beyond §2) | Composite FK(s) | Unique / CHECK |
|---|---|---|---|
| `companies` | `kind`('own' \| 'competitor'), `name`, `country?`, `website?`, `notes?` | — | partial unique `(tenant_id) WHERE kind='own'` |
| `products` | `company_id`, `sku`, `name`, `category?` | `(tenant_id, company_id)→companies` **ON DELETE RESTRICT** (§8 `company_in_use` 409) | unique `(tenant_id, company_id, sku)` |
| `features` | `product_id`, `name`, `description?` | `(tenant_id, product_id)→products` | — |
| `prices` | `product_id`, `amount numeric` (CHECK `amount > '-Infinity'::numeric AND amount < 'Infinity'::numeric AND scale(amount) <= 4 AND length(replace(replace(amount::text, '-', ''), '.', '')) <= 18` — the two bound comparisons reject `NaN` and ±`Infinity`, which pass the scale/length tests on their own), `currency char(3)`, `effective_from date` | `(tenant_id, product_id)→products` | `currency ~ '^[A-Z]{3}$'` |
| `market_share` | `value numeric` (0–1), `period`, `subject_company_id?`, `subject_product_id?`, `subject_region_id?` | three nullable composite FKs → `companies` / `products` / `regions` | `num_nonnulls(subject_*) = 1`; `value BETWEEN 0 AND 1` |
| `revenue` | `product_id`, `amount numeric` (CHECK `amount > '-Infinity'::numeric AND amount < 'Infinity'::numeric AND scale(amount) <= 4 AND length(replace(replace(amount::text, '-', ''), '.', '')) <= 18` — the two bound comparisons reject `NaN` and ±`Infinity`, which pass the scale/length tests on their own), `currency char(3)`, `period` | `(tenant_id, product_id)→products` | `currency ~ '^[A-Z]{3}$'` |
| `reviews` | `product_id`, `rating int`, `title?`, `body?` | `(tenant_id, product_id)→products` | `rating BETWEEN 1 AND 5` |
| `messaging` | `product_id`, `channel`, `content`, `published_at?` | `(tenant_id, product_id)→products` | — |
| `headcount` | `company_id`, `count int`, `as_of date` | `(tenant_id, company_id)→companies` | `count >= 0` |
| `locations` | `region_id`, `name`, `address?`, `country char(2)`, `geom geography(Point,4326)?` | `(tenant_id, region_id)→regions` | `country ~ '^[A-Z]{2}$'`; GiST index on `geom` |
| `store_images` | `product_id`, `url`, `alt_text?` | `(tenant_id, product_id)→products` | — |
| `fx_rates` | `currency char(3)`, `rate_to_base numeric`, `valid_from date` | — | unique `(tenant_id, currency, valid_from)`; `currency ~ '^[A-Z]{3}$'` (the ISO 4217 **shape**, enforced in the database as on `prices`/`revenue`, so a direct write cannot bypass it; membership of the maintained currency list is checked at API entry); `rate_to_base > 0 AND rate_to_base < 'Infinity'::numeric` (positive **and** finite: `NaN > 0` is true in PostgreSQL, so `> 0` alone admits `NaN` and `Infinity`); base-currency row (`currency = tenants.base_currency`) must have `rate_to_base = 1` (trigger) |

## 4. RLS and grants (per table, house rule 5/6)

Four policies `<table>_select|insert|update|delete`, each `TO authenticated`:
- `select`: `app.is_member(tenant_id)` — deliberately no `OR app.is_platform_admin()`: membership and
  platform-admin status are mutually exclusive (spec `001` FR-024, `app.tg_membership_no_platform_admin()`),
  so no tenant member can also satisfy `app.is_platform_admin()`, and platform admins are barred from
  reading a tenant's business data by status alone (spec `001` FR-027, pgTAP `130_platform_admin_exclusivity`).
- `insert` / `update` / `delete`: `app.has_role(tenant_id, array['owner','admin','analyst'])`

**What `select` does and does not enforce (the API-mediated boundary).** `app.is_member(tenant_id)`
is a *tenant* predicate, not a *state* or *scope* predicate. It is the hard, non-negotiable layer:
no member of one tenant reaches another tenant's row, under any code path, and pgTAP
`280_market_data_isolation` proves it. It deliberately does **not** filter by `review_state` and
does **not** narrow a Field Supervisor to an assigned region or store, because neither question can
be answered correctly in this spec:

- `review_state` has no state machine until spec `005`, which owns the lifecycle and the
  `v_approved_*` views. Those views are `security_invoker` and take their isolation from these
  policies (`005` `data-model.md` §5), so the approved-only read rule is layered **on top of** this
  predicate by `005`, not inside it.
- `app.in_assigned_scope` is a frozen P0 signature whose body resolves direct store assignments only
  and correctly returns false for every row that can exist yet; spec `008` replaces the body when
  locations arrive (`0004_foundation_authz_helpers.sql`). There is also no defined scope path from a
  company to a store or region in this spec.

Consequently the **base dimension tables are strictly API-mediated for complex filtering**. The
FastAPI layer reads `review_state` and assignment scope and selects the right surface per caller;
the database enforces tenant isolation and role-based write authority beneath it. This is a
narrowing of *where* a filter lives, never a relaxation of Principle VI: no layer assumes another
has checked, and the two deferred rules are recorded as owned deliverables in §7 rather than left
implicit. Until they land, a Viewer or Field Supervisor reading a base table directly sees every
state -- which is why `280_market_data_isolation` asserts exactly that today, and why spec `005`
owns flipping that assertion when it narrows the read.

Grants:
- `SELECT` to `authenticated` on all columns.
- `INSERT` / `UPDATE` column grants to `authenticated` **excluding `review_state`** and the
  server-maintained `created_at`/`updated_at` (FR-006, FR-008).
- `DELETE` to `authenticated` **with role-based policy**: `app.has_role(tenant_id, array['owner','admin','analyst'])` (retained from house rule 5/6).
- No `review_state` write path for clients; a `BEFORE INSERT OR UPDATE` guard raises if
  `review_state` is set to anything but `draft` (defence-in-depth until spec `005`).
- No `TRUNCATE`/`TRIGGER` to client roles (same posture as the foundation tables).

## 5. Triggers (per table)

- `app.tg_tenant_id_immutable()` — `BEFORE UPDATE OF tenant_id` (house rule 4).
- `app.tg_set_updated_at()` — `BEFORE UPDATE` (house rule 8).
- `app.tg_review_state_draft_only()` — **new, this spec** — `BEFORE INSERT OR UPDATE`, raises `P0009`
  `review_state_not_writable` unless the new `review_state` is `draft` (removed/loosened by spec `005`
  when the transition function takes over).
- `app.tg_method_manual_only()` — **new, this spec** — `BEFORE INSERT OR UPDATE`, raises `P0010`
  `provenance_method_not_yet_supported` unless `method = 'manual'`; dropped by the spec `006`
  migration that creates `uploads` and adds the tenant-matched `source_upload_id` FK.
- `app.tg_fx_rates_base_is_one()` — `BEFORE INSERT OR UPDATE` on `fx_rates`, enforcing
  `rate_to_base = 1` for the row whose `currency = tenants.base_currency` (§3).

## 6. Audit obligation (FR-007)

The database trigger on each market-data table is the **sole audit writer** for every write path — API service, security-definer function, and direct database operation alike. Each create/edit/delete records exactly one audit row in the same transaction as the change, written by the trigger. The API service and any direct client write do **not** call `audit.write`; they rely on the trigger, so no committed change lacks its audit row and no audit row is written without its change. Actions are registry members (`market_data.created|updated|deleted`). Direct INSERT/UPDATE access by authenticated users does not exempt them from this requirement - any committed change without its audit row, or vice versa, is a defect pgTAP/pytest must catch. This preserves auditing for create, edit, and delete operations while ensuring no write bypasses the audit mechanism.

## 7. Forward-only deferrals

- `source_upload_id` gains its tenant-matched composite FK to `uploads` in spec `006` (R6).
- `user_assignments`' composite FK to `locations` and the drop of its P0 `location` CHECK are added by
  the spec `006`/P2 migration (D40) — **not** here, but `locations` is created here so that migration has its target.
- **`review_state` read visibility is spec `005`'s deliverable.** `roles-and-permissions.md` §2
  rule 3 ("Viewers see approved data only; draft, submitted and rejected records are invisible to
  them") is binding and is **not** enforced by this spec's `select` policies. Spec `005` owns the
  narrowing, together with the matching update to `280_market_data_isolation`'s Viewer assertion,
  because it owns the lifecycle that defines which states exist and who may preview them.
- **Field Supervisor region scope landed early, in migration `0074` (ADR 0020, 2026-12-28)**, which
  narrows the reads, adds the scoped write path and replaces the body of `app.in_assigned_scope`.
  §4's statements that a Field Supervisor reads the whole tenant are history from then on. The
  original deferral follows.
- **Field Supervisor region/store scope is spec `008`'s deliverable.** It depends on the
  `app.in_assigned_scope` body that `008` replaces and on the locations model it introduces, and it
  must be designed together with a Field Supervisor's need to see their own submissions. Neither
  this spec nor `005` narrows scope, and `app.in_assigned_scope` is **not** to be modified before
  `008`.

## 8. SQLSTATE → problem map additions

Several conditions share a SQLSTATE, so the mapper resolves by **constraint name** (the error's `constraint` field) and **operation context** (INSERT/UPDATE vs DELETE), not by SQLSTATE alone:

| SQLSTATE | Constraint (name pattern) | Operation | Problem slug | HTTP |
|---|---|---|---|---|
| `P0009` | raised by `tg_review_state_draft_only` | — | `review_state_not_writable` | 422 |
| `P0010` | raised by `tg_method_manual_only` | INSERT/UPDATE | `provenance_method_not_yet_supported` | 422 |
| `23514` | `market_share_*_subject_chk` | — | `market_share_subject_invalid` | 422 |
| `23505` | `companies_own_unique_per_tenant` | — | `own_company_exists` | 409 |
| `23505` | `products_*_sku_key` | — | `duplicate_sku` | 409 |
| `23505` | `fx_rates_*_key` (currency, valid_from) | — | `duplicate_fx_rate` | 409 |
| `23503` | FK on INSERT/UPDATE (child → parent) | INSERT/UPDATE | `cross_tenant_reference` | 422 |
| `23503` | FK on DELETE (`products`→`companies` RESTRICT) | DELETE | `company_in_use` | 409 |

A `23505`/`23503` whose constraint matches none of the above falls back to a generic `uniqueness_conflict` / `reference_conflict` 409 and never leaks the raw constraint text.

These operation-context-aware mappings extend spec `001`'s `contracts/sql-interface.md` §5 map.



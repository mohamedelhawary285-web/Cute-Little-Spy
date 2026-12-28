# Phase 1 Data Model — Market Data Model and Provenance

**Feature**: `004-market-data-model` · **Date**: 2026-12-07 · **Plan**: [plan.md](./plan.md)

This document states the entities as the specification sees them, the rules each field carries, the
shared provenance block, the enum type this spec creates, the migration order, and the mapping from
every functional requirement to the thing that enforces it. Verbatim DDL belongs in the P2.1 design
notes and the migrations themselves; this document is the contract the migrations must satisfy.

---

## 1. House rules, applied to every dimension table

The nine house rules of spec `001` `data-model.md` §1 apply unchanged to every table here and are not
repeated per table:

1. `tenant_id uuid NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE`
2. `UNIQUE (tenant_id, id)`
3. Every child reference includes the tenant: `FOREIGN KEY (tenant_id, parent_id) REFERENCES parent (tenant_id, id)`
4. `BEFORE UPDATE` trigger `app.tg_tenant_id_immutable()`
5. RLS enabled with **exactly four** policies `<table>_select|insert|update|delete`, each `TO authenticated`
6. Explicit `GRANT` per table, by column where a column must never be written by a client
7. A leading `(tenant_id, …)` index on every access path
8. `created_at`, and `updated_at` maintained by `app.tg_set_updated_at()`
9. The table's pgTAP file lands in the same pull request

Every table in this spec **is** tenant-owned (none is on the seven-name untenanted allow-list), so all
nine apply everywhere.

## 2. The shared provenance + review block

Every dimension table (and `companies`) carries these columns in addition to its own fields:

| Column | Type | Rule |
|---|---|---|
| `tenant_id` | `uuid NOT NULL` | House rule 1 |
| `review_state` | `app.review_state NOT NULL DEFAULT 'draft'` | Withheld from client write grants; a guard rejects any non-`draft` value until spec `005` (FR-006) |
| `method` | `text NOT NULL` | One of `manual`, `mapped`, `ai` (CHECK). Spec `008` widens this CHECK forward-only to add `observed` (field ops) |
| `confidence` | `numeric(3,2) NULL` | CHECK `confidence IS NULL OR confidence BETWEEN 0 AND 1`; required (NOT NULL via CHECK) when `method = 'ai'`, else null |
| `source_upload_id` | `uuid NULL` | Provenance to `uploads`; **no FK yet** — the tenant-matched composite FK is added by spec `006` (R6) |
| `source_locator` | `text NULL` | Row / cell / page in the source; may be null when no source location applies |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` | House rule 8 |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` | Maintained by `app.tg_set_updated_at()` |

**Provenance integrity (CHECK + guard):** `method = 'ai'` ⇒ `confidence IS NOT NULL`; `method = 'ai'` ⇒ `source_upload_id IS NOT NULL`; `confidence IS NULL OR confidence BETWEEN 0 AND 1`; `method = 'manual'` ⇒ `source_upload_id IS NULL`; `method = 'mapped'` ⇒ `source_upload_id IS NOT NULL`.

**Manual-only until spec `006` (guard, not a CHECK):** a non-null `source_upload_id` proves nothing in
this spec — there is no `uploads` table and therefore no foreign key to validate it against, so any
uuid would pass. A `BEFORE INSERT OR UPDATE` guard `app.tg_method_manual_only()` therefore **rejects
`method` values other than `'manual'`** outright, raising `P0010`
`provenance_method_not_yet_supported` (422). The guard — not the `source_upload_id` CHECKs — is what
keeps unverifiable provenance out of the tables; it is dropped by the spec `006` migration that
creates `uploads` and adds the tenant-matched `source_upload_id` FK, at which point `mapped` and `ai`
become writable and the CHECKs above take over. `observed` follows once spec `008` widens the method
CHECK.

**Exception — `fx_rates`:** as tenant-maintained operational config it carries `review_state` for uniformity but is **not** behind the approved-view gate; its rows are consumed regardless of `review_state` (see §4.12), so a tenant's own rate never waits for approval.

## 3. Enum type created by this spec

`app.review_state` — seven values in order: `draft`, `submitted`, `under_review`,
`correction_requested`, `resubmitted`, `approved`, `rejected`. **Type only.** The transition semantics,
`app.transition_record()`, `record_reviews`, and the `v_approved_*` views are spec `005` (R4). No other
enum is created here (`method` is a CHECK-constrained `text`, not an enum, so field ops can extend its
meaning without an enum migration).

## 4. Entities

`companies` is the registry. Most of the eleven dimensions hang off it (directly or through
`products`); the exceptions are `fx_rates` (tenant-scoped only, no dimension parent) and `locations`
(parented by `regions`). All carry the §2 block.

### 4.1 `companies`
- Fields: `kind text NOT NULL` (`own` | `competitor`), `name text NOT NULL`, `country text NULL` (`^[A-Z]{2}$`), `website text NULL`, `notes text NULL`.
- Constraints: **partial unique** `companies_own_unique_per_tenant` on `(tenant_id) WHERE kind = 'own'` — at most one own-company per tenant (spec clarification 2026-12-03).
- Relationships: parent of `products`, `headcount`; a possible `market_share` subject.

### 4.2 `products`
- Fields: `company_id uuid NOT NULL`, `sku text NOT NULL`, `name text NOT NULL`, `category text NULL`.
- Composite FK: `(tenant_id, company_id) → companies (tenant_id, id)`.
- Unique: `(tenant_id, company_id, sku)`.
- Delete behaviour: the `(tenant_id, company_id)` FK is `ON DELETE RESTRICT` (deleting a company that still has products raises `company_in_use` 409); the separate `tenant_id → tenants` FK stays `ON DELETE CASCADE` (house rule 1).
- The two do not collide: deleting a tenant that owns a company **and** a product under it succeeds, cascading both tables. Verified on PostgreSQL 17.12 against this exact constraint shape — the `RESTRICT` child FK does not block the tenant cascade, because both children are removed by the same cascade. A pgTAP case asserts it (T020/T021 sweeps).
- Parent of `features`, `prices`, `revenue`, `reviews`, `messaging`, `store_images`; a possible `market_share` subject.

### 4.3 `features`
- Fields: `product_id uuid NOT NULL`, `name text NOT NULL`, `description text NULL`.
- Composite FK: `(tenant_id, product_id) → products (tenant_id, id)`.

### 4.4 `prices`
- Fields: `product_id uuid NOT NULL`, `amount numeric NOT NULL` (CHECK `scale(amount) <= 4 AND length(replace(replace(amount::text, '-', ''), '.', '')) <= 18`), `currency char(3) NOT NULL` (`^[A-Z]{3}$`, ISO 4217 validated against maintained currency list), `effective_from date NOT NULL`.
- Composite FK: `(tenant_id, product_id) → products (tenant_id, id)`.
- Stored in original currency; conversion is read-only via `v_prices_base_currency` (spec `005`+) over `fx_rates`. **No pre-converted base amount** (FR-005).
- **Precision**: `amount` is stored as unconstrained `numeric`. API entry points validate the original value before any coercion: amounts with more than four decimal places or more than 18 total digits are rejected before storage, rather than rounding or silently truncating them. Database-level CHECKs enforce `amount > '-Infinity'::numeric AND amount < 'Infinity'::numeric AND scale(amount) <= 4 AND length(replace(replace(amount::text, '-', ''), '.', '')) <= 18` so direct writes cannot bypass the limit. The two bound comparisons are load-bearing: `scale()` returns NULL for `NaN` and `Infinity`, so the scale and length tests pass them through on their own. Accepted amounts retain the original value as required by FR-005.

### 4.5 `market_share`
- Fields: `value numeric NOT NULL` (CHECK `0 <= value <= 1`), `period text NOT NULL` (e.g. `2026-Q1`), and **exactly one** of `subject_company_id uuid`, `subject_product_id uuid`, `subject_region_id uuid`.
- Composite FKs (each nullable): `(tenant_id, subject_company_id) → companies`, `(tenant_id, subject_product_id) → products`, `(tenant_id, subject_region_id) → regions`.
- CHECK: `num_nonnulls(subject_company_id, subject_product_id, subject_region_id) = 1` (FR-009).

### 4.6 `revenue`
- Fields: `product_id uuid NOT NULL`, `amount numeric NOT NULL` (CHECK `amount > '-Infinity'::numeric AND amount < 'Infinity'::numeric AND scale(amount) <= 4 AND length(replace(replace(amount::text, '-', ''), '.', '')) <= 18` — the two bound comparisons are the same ones §4.4 carries on `prices.amount`, and load-bearing for the same reason: `scale()` returns NULL for `NaN` and `Infinity`, so the scale and digit-length tests pass them through on their own), `currency char(3) NOT NULL` (`^[A-Z]{3}$`, ISO 4217 validated against maintained currency list), `period text NOT NULL`.
- Composite FK: `(tenant_id, product_id) → products (tenant_id, id)`.

### 4.7 `reviews`
- Fields: `product_id uuid NOT NULL`, `rating integer NOT NULL` (CHECK `1..5`), `title text NULL`, `body text NULL`.
- Composite FK: `(tenant_id, product_id) → products (tenant_id, id)`.

### 4.8 `messaging`
- Fields: `product_id uuid NOT NULL`, `channel text NOT NULL`, `content text NOT NULL`, `published_at timestamptz NULL`.
- Composite FK: `(tenant_id, product_id) → products (tenant_id, id)`.

### 4.9 `headcount`
- Fields: `company_id uuid NOT NULL`, `count integer NOT NULL` (CHECK `>= 0`), `as_of date NOT NULL`.
- Composite FK: `(tenant_id, company_id) → companies (tenant_id, id)`.

### 4.10 `locations`
- Fields: `region_id uuid NOT NULL`, `name text NOT NULL`, `address text NULL`, `country char(2) NOT NULL` (`^[A-Z]{2}$`), `geom geography(Point,4326) NULL`.
- Composite FK: `(tenant_id, region_id) → regions (tenant_id, id)`.
- Index: GiST on `geom` (for nearest-store match, specs `006`/`008`).
- **Enables D40**: the spec `006`/P2 migration adds `user_assignments`' composite FK to `locations` and drops the P0 `CHECK (location_id IS NULL)` on `user_assignments`. That drop is **not** in this spec; `locations` is created here so that later migration has its target.

### 4.11 `store_images`
- Fields: `product_id uuid NOT NULL`, `url text NOT NULL`, `alt_text text NULL`.
- Composite FK: `(tenant_id, product_id) → products (tenant_id, id)`.
- The binary lives in a private Storage bucket introduced by spec `006`; `url` is the reference only.

### 4.12 `fx_rates`
- Fields: `currency char(3) NOT NULL` (CHECK `currency ~ '^[A-Z]{3}$'` — the ISO 4217 **shape** is enforced in the database, as on `prices.currency`, so a direct write cannot bypass it; membership of the maintained ISO 4217 currency list is validated at API entry), `rate_to_base numeric NOT NULL` (CHECK `rate_to_base > 0 AND rate_to_base < 'Infinity'::numeric` — positive **and** finite. `numeric` *does* accept `NaN`, `Infinity` and `-Infinity`, and PostgreSQL orders `NaN` above every other numeric, so `rate_to_base > 0` alone admits both `NaN` and `Infinity`; the upper bound is what excludes them), `valid_from date NOT NULL`.
- Unique: `(tenant_id, currency, valid_from)`.
- Base currency: the tenant's base is `tenants.base_currency` (spec `001`). `rate_to_base` is the number of base-currency units per one unit of `currency`. A row whose `currency = tenants.base_currency` MUST have `rate_to_base = 1`, enforced by a trigger (a CHECK cannot read another table).
- Lookup: ranges are open-ended — there is no `valid_to`; for a currency and date, approved-data consumers filter to rates with matching currency and `valid_from ≤ date`, then select the row with the greatest `valid_from`. This ensures exactly one rate is ever in effect and overlaps cannot occur. **Per effective-date breakpoint: when the tenant's base currency changes (see "Safeguard — base-currency change" below), all `fx_rates` rows are re-expressed in the new base as of each `valid_from` date, so no rate carries an outdated base forward.**
- Tenant-maintained operational **config**: `fx_rates` carries the §2 provenance columns but is **exempt from the review gate** — its rows are usable the moment they are inserted, and `v_prices_base_currency` (spec `005`+) reads them regardless of `review_state`, so a tenant's own rate never waits for second-person approval.
- **Safeguard — base-currency change**: changing `tenants.base_currency` re-expresses its whole rate set in the new base as **one transactional operation**, so no row is ever left anchored to
  the old base. The order is fixed and is part of the contract:
  1. **Take the lock first.** The rebase acquires the shared tenant-level advisory lock (`pg_advisory_xact_lock` on the tenant) as its first statement, before reading anything.
  2. **Then read the snapshot.** The old-rate snapshot is read *after* the lock is held, inside the same transaction, so it reflects every rate committed before the lock was granted. A snapshot established before lock acquisition — for example by a `REPEATABLE READ` transaction that began earlier — MUST NOT be used: it can miss a rate another writer committed while the rebase was waiting, and the rebase would then re-express a stale set.
  3. **Then rebase and commit**, still holding the lock.
  Every path that can change a rate takes the same lock before writing — the API service, security-definer functions, **and direct database writes by any authorized role** — so inserts, updates and deletes are serialized against the whole rebase rather than racing it. Transaction atomicity alone is never the only guard. For every effective-rate breakpoint `valid_from`, upsert a row for every effective
  currency (even if no row exists at that breakpoint), calculating each `rate_to_base` from the old-rate
  snapshot and applying the divisor `r` at that breakpoint — the new base currency
  `rate_to_base` at that `valid_from` (old-base units per one new-base unit). If any required breakpoint
  has no rate for the incoming base currency (no `r`), the base change is rejected — no rate is fabricated.
  Then, in that same transaction:
  - every effective currency row (other than the new base) is upserted with
    `rate_to_base = rate_to_base / r`;
  - the new base currency row becomes `rate_to_base = 1`;
  - the old base currency gets `rate_to_base = 1 / r` — upserted on
    `(tenant_id, currency, valid_from)`, so if a row already exists at that `valid_from` it is
    updated in place and the unique index cannot collide.
- **Every rate write names the base it was computed against.** The lock serializes writers but does
  not tell a waiting writer that the base moved underneath it: a rate computed as "units of the old
  base" would otherwise commit, unchanged, straight after a rebase. So each write path — the API
  service, security-definer functions, **and direct database writes by any authorized role** — MUST
  supply the base currency it believes is current (the tenant's `base_currency`, or an equivalent
  version token for it). The write takes the **same** tenant-level advisory lock the rebase uses,
  then, inside that transaction and only after the lock is held, re-reads `tenants.base_currency`
  and compares it with the supplied value. The reread MUST use a **fresh snapshot** — established
  after the lock was granted, by the same rule the rebase's old-rate snapshot follows above: a
  `REPEATABLE READ` transaction that began before the lock was acquired MUST NOT supply the reread,
  or it could compare the write against a base a committed rebase has already replaced. On a
  mismatch the write is **rejected** — the caller
  re-reads the new base and recomputes; nothing is silently re-anchored or converted on its behalf.
  A write that supplies no expected base is refused on the same grounds.
- **The expected-base rule governs rate writes, not tenant destruction.** A DELETE driven by the
  `tenant_id` ON DELETE CASCADE supplies no expected base and could supply none — the tenant row is
  already gone from the transaction's snapshot when its cascade fires — so applying the rule to it
  would make any tenant holding a single rate permanently undeletable, the FR-050 failure that
  migration 9's `app.tg_audit_log_append_only()` exists to avoid on `audit_log`. The guard therefore
  exempts exactly that path, by the same two-part test and for the same reason: the DELETE was
  issued BY another trigger (`pg_trigger_depth() > 1`, i.e. the foreign key's own RI cascade, never a
  statement of the caller's) **and** no `tenants` row with that id remains. A direct delete of a
  tenant's rates — including one issued later in the same transaction as the tenant delete — is
  still a rate write and still bound by the lock and the expected-base rule.

## 5. Write access and audit

- **Write roles (FR-008):** the `insert`/`update`/`delete` policies and column grants permit Owner,
  Admin, Analyst; Viewer and Field Supervisor get `select` only. Field-supervisor data entry is spec
  `008`. *Amended by ADR 0020 (`0074`): a Field Supervisor's `select` is narrowed to their regions,
  their `update` to their own records in `correction_requested`, and they create through
  `app.submit_field_record`.*
- **`review_state` (FR-006):** excluded from every client `insert`/`update` column grant; a guard
  rejects any attempt to create or set a non-`draft` value until spec `005`.
- **Audit (FR-007):** the database trigger on each market-data table is the sole audit writer;
  each create/edit/delete records exactly one audit row in the same transaction as the change. The
  CRUD service and any direct client write do **not** call `audit.write`; they rely on the trigger.
  **The trigger must not fire against a tenant being destroyed.** `audit_log.tenant_id` is
  `NOT NULL REFERENCES public.tenants(id)`, so an audit row written for a cascaded DELETE would
  reference a parent already removed in the same transaction and be rejected by that foreign key,
  taking the whole tenant deletion with it (FR-050; `audit.write` would also refuse, since it
  requires a membership in a tenant that no longer exists). Each per-table audit trigger therefore
  skips the RI-cascade delete path on the same two-part test migration 9 uses
  (`pg_trigger_depth() > 1` **and** no surviving `tenants` row), which is sound because the trail
  being protected is scoped to the tenant that is going away; T020/T021's pgTAP sweeps assert that a
  tenant holding market-data rows can in fact be deleted, and that every non-cascade
  create/edit/delete still writes exactly one audit row.
  Actions come from the closed registry in `packages/py-core/domain/audit_actions.py` (e.g.
  `market_data.created`, `market_data.updated`, `market_data.deleted`), extended by this spec.

## 6. Migration order (P2.1)

Forward-only, continuing **after** the foundation migration set (spec `001` and its corrections). The
logical order is fixed; the CLI's numeric/timestamp prefix only has to preserve it. Exact prefixes are
assigned in `tasks.md`.

| # | Migration | Adds |
|---|---|---|
| M1 | `market_data_enums` | `app.review_state` enum **type** (R4) |
| M2 | `market_data_companies` | `companies` + partial-unique own-company index, policies, pgTAP |
| M3 | `market_data_products` | `products` (+ `features`), policies, pgTAP |
| M4 | `market_data_pricing` | `prices`, `revenue`, policies, pgTAP |
| M5 | `market_data_signals` | `market_share` (three typed subject FKs + CHECK), `reviews`, `messaging`, `headcount`, policies, pgTAP |
| M6 | `market_data_fx_rates` | `fx_rates`, policies, pgTAP |
| M7 | `market_data_locations` | `locations` (PostGIS `geom`, GiST index), policies, pgTAP |
| M8 | `market_data_store_images` | `store_images`, policies, pgTAP |

Helpers and the audit path already exist (spec `001`). `products` precedes the dimensions that
reference it; `companies` precedes `products`; `regions` already exists for `locations`/`market_share`.

## 7. State transitions

`review_state` starts at `draft`. **No transition logic is in this spec.** Rows are created at `draft`
and cannot be moved to any other state through a `004` code path (FR-006). The full state machine
(`draft → submitted → under_review → {approved | correction_requested → resubmitted → …}`), the
self-approval ban, and `v_approved_*` are spec `005`.

## 8. Requirement → enforcer map

| Requirement | Enforced by |
|---|---|
| **FR-001** `tenant_id` immutable | House rule 4 trigger `app.tg_tenant_id_immutable()` on every table + pgTAP `*_immutability` |
| **FR-002** rows confined to tenant | House rule 5 four-policy RLS, each keyed on membership; pgTAP per-table isolation |
| **FR-003** cross-tenant lookup reveals nothing | RLS returns zero rows (not an error); repository raises one `not_found` (spec `001` RD-06) |
| **FR-004** tenant-matched composite FKs | House rule 3 on every reference, incl. `market_share`'s three typed subject FKs and the deferred `source_upload_id`/`locations` FKs (specs `006`/P2) |
| **FR-005** original-currency prices | `prices.amount` + `currency` only; conversion via `v_prices_base_currency` (spec `005`+) over `fx_rates` |
| **FR-006** no `approved` before spec `005` | `review_state` withheld from client grants + insert/update guard rejecting non-`draft` |
| **FR-007** every change audited | The per-table database trigger is the **sole** audit writer, one row per create/edit/delete in the same transaction (§5); the CRUD service does **not** call `audit.write`; pgTAP/pytest assert exactly one audit row per change |
| **FR-008** write access by role | `insert/update/delete` policies + column grants limited to Owner/Admin/Analyst; pgTAP role checks |
| **FR-009** `market_share` exactly one subject | Three typed composite FKs + `num_nonnulls(...) = 1` CHECK; pgTAP rejects zero/multiple |

## 9. Deliberately not here

Review state machine, `app.transition_record()`, `record_reviews`, `v_approved_*` (spec `005`);
uploads, parsers, mapping templates (spec `006`); AI extraction and summaries (spec `007`); field
operations and the `observed` write path (spec `008`); research-project narrowing filter (spec `009`).





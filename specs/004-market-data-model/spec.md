# Feature Specification: Market Data Model and Provenance

**Feature Branch**: `004-market-data-model`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "read phase 2 from docs/implementation-plan.md and create the market data model spec from FB-002 and FB-003"

**Phase**: P2 (Sun 3 Jan → Thu 21 Jan 2027, Gate 2 Thu 21 Jan 2027)

**Requirements source**: FB-002 · FB-003 · **Spec order**: fourth of fifteen (`implementation-plan.md` §7)

**Governing decisions**: D5, D14, D27, D30, D36, D38, D40, D46, D47 · ADR 0005 · Constitution 1.4.0 Principles I, V, VI, VII, X

## Clarifications

### Session 2026-12-03

- Q: Every market-data record must show provenance — source file, mapping method, AI confidence — but the review lifecycle (submitted → under_review → approved/rejected) is spec `005`. Where does `review_state` live? → A: **The `app.review_state` enum type is created in spec `004`'s P2.1 migration as a prerequisite, because a table column cannot reference a type that does not exist and spec `004` (fourth) runs before spec `005` (fifth). Spec `005` (P2.2) owns the review state machine built on that type — the transitions, `app.transition_record()`, `record_reviews`, and the `v_approved_*` views. Spec `004` creates only the enum type and the tables carrying a `review_state app.review_state not null default 'draft'` column; it never defines transition logic.**

- Q: The feature brief says `"status" (pending_review|approved|rejected)` but the constitution's review state machine has seven states. → A: **The seven-state enum (its type created in spec `004`; its state machine owned by spec `005`) is the single source**: `draft`, `submitted`, `under_review`, `correction_requested`, `resubmitted`, `approved`, `rejected`. FB-002's three-value shorthand is superseded by the constitution's state machine (D14, D27). Every market-data table carries `review_state app.review_state not null default 'draft'`.

- Q: Money is stored in original currency and also shown in base currency via tenant-maintained rates (D5). Where do FX rates live? → A: **`fx_rates` is created in spec `004`** — it is a tenant-owned dimension table with `currency`, `rate_to_base`, `valid_from`, and a unique `(tenant_id, currency, valid_from)` constraint. The `v_prices_base_currency` view that consumes it is spec `005` or later.

- Q: Store-level assignment scope (locations, user_assignments.location_id) — D40 says this arrives in P2, but locations is a P2.1 table. → A: **`locations` is created in spec `004`** with a composite FK to `regions`. The `user_assignments.location_deferred` CHECK from P0 is dropped by the spec `006` migration that adds `user_assignments`' composite FK to `locations` (D40) — not by spec `004`. Until spec `006` lands, `scope_type: "location"` returns `assignment_target_not_yet_supported` 422.

- Q: `companies.kind = 'own'` must be unique per tenant (FB-003). → A: **A partial unique index `companies_own_unique_per_tenant` on `(tenant_id)` where `kind = 'own'`** enforces this at the database level.

- Q: Provenance columns reference `uploads` (`source_upload_id`), but uploads and ingestion are spec `006` (P2.4–P2.5), which runs after spec `004`. How can the foreign key exist before `uploads` does? → A: **Spec `004` creates the `source_upload_id` column (nullable) on every dimension table, but the tenant-matched foreign key to `uploads` is added by the spec `006` migration that creates `uploads`** — forward-only, exactly like the composite FK to `locations` (D40). Until spec `006` lands, no `mapped` or `ai` record can be recorded (there is no upload to reference), so within spec `004` the only populated provenance path is `method = 'manual'` with a null `source_upload_id`. The mapped- and AI-record scenarios in User Story 7 are therefore exercised once spec `006` provides `uploads`.

### Session 2026-12-07

- Q: `market_share.subject_id` is polymorphic (`company` | `product` | `region`), but FR-004 requires tenant-matched composite foreign keys and a single column cannot carry one. How is integrity enforced? → A: **Replace `subject_id` + `subject_type` with three typed nullable columns — `subject_company_id`, `subject_product_id`, `subject_region_id` — each a tenant-matched composite FK to `companies` / `products` / `regions` respectively, plus a CHECK that exactly one is set.**
- Q: The plan lists `locations (PostGIS)` but the spec had no geospatial field. Does `locations` carry coordinates? → A: **Yes — `locations` carries `geom geography(Point,4326) NULL` for the store's coordinates, enabling the nearest-store match that field photos need (specs `006`/`008`).**
- Q: The plan's P2.1 lists a "history trigger"; is per-record change history in scope for spec `004`? → A: **Yes, via audit, not a separate history table: every create, edit and delete on any dimension writes exactly one `audit.write` row (spec `001`'s `audit_log`) in the same transaction. No per-dimension `*_history` table is introduced.**
- Q: Which roles may create, edit or delete market-data records (the four RLS policies per table)? → A: **Owner, Admin and Analyst may write every dimension; Viewer and Field Supervisor are read-only here. Field Supervisors contribute data only through field operations (spec `008`), never by direct dimension CRUD.** **Amended 2026-12-28 (D78, D79, ADR 0020):** a Field Supervisor also sends in records that have a place, inside their assigned regions, and reads only those regions.


## Canonical terms

| Term | Means | Never means |
|---|---|---|
| **Tenant** | One customer organisation — the unit of data isolation and billing | A competitor, or the customer's own company profile |
| **Company** | A market-research subject: the customer's own company profile, or a competitor | The customer organisation itself |
| **Dimension** | One category of market data: products, features, prices, market share, revenue, reviews, messaging, headcount, locations, store images, FX rates | A dimension table's row |
| **Provenance** | Where a record came from: `source_upload_id`, `source_locator`, `method`, `confidence`, plus review-state audit trail | The data's value |
| **Approved view** | `v_approved_<dimension>` — only `review_state = 'approved'` rows feed dashboards, comparison, reports, AI retrieval | Any view that includes pending or rejected rows |

## Dimension definitions

Every dimension table carries the shared provenance and tenant-boundary columns: `tenant_id uuid NOT NULL`, `review_state app.review_state NOT NULL DEFAULT 'draft'`, `source_upload_id uuid NULL` (FK to `uploads`, added by spec `006`), `source_locator text NULL`, `method text NOT NULL` (one of `manual`, `mapped`, `ai`), `confidence numeric(3,2) NULL` (required when `method = 'ai'`), `created_at timestamptz NOT NULL DEFAULT now()`, `updated_at timestamptz NOT NULL DEFAULT now()`. Each dimension below adds its own record fields and relationships; implementers can derive each table's schema and manual-entry CRUD payload from this table without assuming unspecified fields. **Exception — `fx_rates`:** it is tenant-maintained operational config, so it carries these columns for uniformity but is **exempt from the review gate** — its rows are usable the moment they are inserted and are read regardless of `review_state`, since a tenant's own rate must not wait for second-person approval.

| Dimension | Required record fields | Relationships | Unique Key | Notes |
|---|---|---|---|---|
| `products` | `company_id uuid NOT NULL`, `sku text NOT NULL`, `name text NOT NULL`, `category text NULL` | `company_id → companies(tenant_id, id)` composite FK; tenant-scoped | `unique (tenant_id, company_id, sku)` | `sku` unique within `(tenant_id, company_id)` |
| `features` | `product_id uuid NOT NULL`, `name text NOT NULL`, `description text NULL` | `product_id → products(tenant_id, id)` composite FK; tenant-scoped | — | |
| `prices` | `product_id uuid NOT NULL`, `amount numeric NOT NULL`, `currency text NOT NULL` (ISO 4217, 3 uppercase letters), `effective_from date NOT NULL` | `product_id → products(tenant_id, id)` composite FK; tenant-scoped; stored in original currency, converted read-only via `fx_rates` | — | `amount` always stored as entered; no pre-converted base-currency amount |
| `market_share` | `value numeric NOT NULL` (fraction 0–1), `period text NOT NULL` (e.g. `2026-Q1`), and **exactly one** of `subject_company_id uuid`, `subject_product_id uuid`, `subject_region_id uuid` | each `subject_*_id` is a tenant-matched composite FK to `companies`/`products`/`regions` `(tenant_id, id)`; tenant-scoped; a CHECK enforces exactly one subject column is set | — | Typed nullable FK columns replace the former polymorphic `subject_id` + `subject_type`; value is a share fraction, period is the measurement window |
| `revenue` | `product_id uuid NOT NULL`, `amount numeric NOT NULL`, `currency text NOT NULL`, `period text NOT NULL` | `product_id → products(tenant_id, id)` composite FK; tenant-scoped | — | |
| `reviews` | `product_id uuid NOT NULL`, `rating integer NOT NULL` (1–5), `title text NULL`, `body text NULL` | `product_id → products(tenant_id, id)` composite FK; tenant-scoped | — | |
| `messaging` | `product_id uuid NOT NULL`, `channel text NOT NULL`, `content text NOT NULL`, `published_at timestamptz NULL` | `product_id → products(tenant_id, id)` composite FK; tenant-scoped | — | |
| `headcount` | `company_id uuid NOT NULL`, `count integer NOT NULL` (≥ 0), `as_of date NOT NULL` | `company_id → companies(tenant_id, id)` composite FK; tenant-scoped | — | |
| `locations` | `region_id uuid NOT NULL`, `name text NOT NULL`, `address text NULL`, `country text NOT NULL` (`^[A-Z]{2}$`), `geom geography(Point,4326) NULL` | `region_id → regions(tenant_id, id)` composite FK; tenant-scoped | — | Created in spec `004` P2.1; `geom` carries the store's coordinates (PostGIS) for the nearest-store match in specs `006`/`008` |
| `store_images` | `product_id uuid NOT NULL`, `url text NOT NULL`, `alt_text text NULL` | `product_id → products(tenant_id, id)` composite FK; tenant-scoped | — | |
| `fx_rates` | `currency text NOT NULL` (ISO 4217), `rate_to_base numeric NOT NULL` (> 0), `valid_from date NOT NULL` | tenant-scoped | `unique (tenant_id, currency, valid_from)` | Tenant-maintained operational config; **exempt from the review gate** (usable on insert); consumed by `v_prices_base_currency` (spec `005`+) |


## Why this spec comes after foundation

Every table in this spec belongs to exactly one tenant. Until the tenant boundary (spec `001`) is built and proven — `tenant_id NOT NULL`, composite unique keys, immutability triggers, four-policy RLS, catalogue-driven coverage tests — no market-data table can be created safely on top of it. A defect here is tenant data leakage, which is unrecoverable after real customer data exists.

**Deliberately not in this specification.** The review state machine — `app.transition_record()`, `record_reviews`, `v_approved_*` views, and the `review_state` enum's transition semantics — is spec `005` (P2.2); the enum **type** itself is created in spec `004` as a prerequisite (see Clarifications). Uploads, parsing, mapping templates, spreadsheet ingestion are spec `006` (P2.4–P2.5). AI extraction and summaries are spec `007` (P2.6). Field operations (`field_visits`, `observations`, `correction_requests`) are spec `008` (P2.7). Research projects (`research_projects`, `project_companies`, `project_members`) are spec `009` (P2.8).


## User Scenarios & Testing *(mandatory)*

### User Story 7 - Every number traces to its source (Priority: P1) 🎯 MVP

As an Analyst, I can see where every market-data record came from: which uploaded file, row or page, whether it was typed manually, mapped from a spreadsheet, or extracted by AI, the AI's confidence score, and who approved it and when.

**Why this priority**: Traceability is the product's central data-quality promise. Without provenance, an analyst cannot trust a dashboard number, and a wrong column mapping can silently corrupt thousands of rows.

**Independent Test**: Create two tenants, each with companies, products and prices. Each record carries `source_upload_id`, `source_locator`, `method` and `confidence`. Query every dimension table and confirm every row has a non-null `source_upload_id` or `method = 'manual'`, that `method = 'ai'` rows always carry `confidence`, and that `method = 'mapped'` or `method = 'ai'` rows carry a non-null `source_locator` whenever a source location applies (the row, cell, or page in an uploaded file); rows with no applicable source location may leave `source_locator` null. Because `uploads` arrives in spec `006`, the `mapped` and `ai` cases are verified once spec `006` is delivered; within spec `004` the exercised path is `method = 'manual'` with a null `source_upload_id`.

**Acceptance Scenarios**:

1. **Given** a manually entered price record, **When** it is queried, **Then** `method = 'manual'` and `source_upload_id` is null.
2. **Given** a spreadsheet-mapped price record, **When** it is queried, **Then** `method = 'mapped'`, `source_upload_id` references an `uploads` row, and `source_locator` is non-null, identifying the source row or cell.
3. **Given** an AI-extracted price record, **When** it is queried, **Then** `method = 'ai'` and `confidence` is not null.
4. **Given** a price record from tenant A, **When** a member of tenant B queries it by identifier, **Then** the response is indistinguishable from "does not exist" (FR-002, FR-003).
5. **Given** any market-data table, **When** an attempt is made to change its `tenant_id`, **Then** the change is refused (FR-001).


---

### User Story 8 - Manual add, edit and delete for every dimension (Priority: P1) 🎯 MVP

As an Analyst, I can add, edit and delete records for any market-data dimension manually through the API. Each record enters at `draft` — never `submitted` or `approved` — and requires review by a second person before it appears in dashboards. The one exception is `fx_rates`: as tenant-maintained operational config it is exempt from the review gate, so a rate I enter is usable in base-currency conversion immediately, regardless of its `review_state`.

**Why this priority**: Analysts must be able to correct data without waiting for a spreadsheet upload. The no-approved-on-insert rule (D27) is the safety net that keeps bad data out of approved views.

**Independent Test** (spec `004` scope): For each dimension table, insert a row through the API as an Analyst and confirm it is created at the only initial `review_state` spec `004` permits — `'draft'` (the default); any attempt to create it at `'submitted'`, `'approved'`, or any other state is rejected (FR-006). Then confirm the `fx_rates` exemption: insert an `fx_rates` row the same way, confirm it too lands at `'draft'`, and confirm it is **already usable** — a rate lookup for its `(currency, valid_from)` returns it while it is still `draft`, whereas a `draft` row in any other dimension is not yet usable for dashboards. The approval workflow is spec `005`; once it is built, run the following as integration tests: submit the `draft` row; confirm a self-approval attempt by the submitter is refused (self-approval ban); confirm approval by a different Analyst succeeds; confirm the row then appears in `v_approved_<dimension>`; and confirm `v_prices_base_currency` converts using a `draft` `fx_rates` row, there being no `v_approved_fx_rates`.

**Acceptance Scenarios**:

1. **Given** an Analyst, **When** they insert a product, **Then** `review_state = 'draft'` (the default); any attempt to create it at `'submitted'`, `'approved'`, or any other state is rejected (FR-006).
1b. **Given** an Analyst, **When** they insert an `fx_rates` row, **Then** it lands at `review_state = 'draft'` like every other dimension, **and** it is immediately available to rate lookup and base-currency conversion without review — while a `draft` row in any other dimension remains unusable until spec `005`'s approval path promotes it.
2. *(spec `005`)* **Given** a submitted record, **When** the submitter attempts to approve it, **Then** the transition is refused with `self_approval_forbidden`.
3. *(spec `005`)* **Given** a submitted record, **When** a different Analyst approves it, **Then** it appears in `v_approved_products`.
4. *(spec `005`)* **Given** an approved record, **When** it is edited under `reopen_review` policy, **Then** it returns to `under_review` and leaves `v_approved_*` until re-approved.
5. *(spec `005`)* **Given** any dimension table, **When** queried through its `v_approved_*` view with a pending record present, **Then** no non-approved row is returned.

> Scenarios 2–5 describe the spec `005` approval workflow (transitions, `v_approved_*`); they are **not** spec-004 acceptance gates and are verified once spec `005` lands (see Independent Test).


## Requirements *(mandatory)*

FR-001 – FR-003 are the foundation (spec `001`) tenant-boundary guarantees that every market-data table in this spec MUST uphold; they are stated here because this spec's acceptance scenarios reference them.

- **FR-001 — `tenant_id` is immutable.** Every market-data table carries `tenant_id NOT NULL`, and a row's `tenant_id` can never change after insert (enforced by an immutability trigger, as on the foundation tables). *(US7 scenario 5.)*
- **FR-002 — Rows are confined to their tenant.** Row-level security restricts every market-data row to its owning tenant for all operations; a member of one tenant can never read, write, or detect a row belonging to another.
- **FR-003 — Cross-tenant lookups reveal nothing.** When a member of tenant B queries a tenant A row by its identifier, the response is indistinguishable from "does not exist" — no row, and no error that discloses the row's existence. *(US7 scenario 4.)*
- **FR-004 — Every reference to a tenant-owned record is tenant-matched.** Each foreign key from a market-data row to another tenant-owned record — product → company, price → product, any dimension row → its `uploads` provenance row, assignment → `locations`/`regions`, and so on — MUST be a tenant-scoped composite foreign key (or an equivalent check), so a reference can never cross a tenant boundary. This applies to every such relationship, not only `locations`.
- **FR-005 — Prices are stored in their original currency.** Each price row stores its amount in the original currency, identifies that currency, and links to the product it prices. Amounts are always stored as entered; conversion to the tenant's base currency is read-only, through the `v_prices_base_currency` view (spec `005` or later) over the `fx_rates` table (this spec). No row stores a pre-converted base-currency amount.
- **FR-006 — No record reaches `approved` before spec `005`.** Until spec `005` installs the transition logic, clients MUST NOT be able to set `review_state` to any value other than the `'draft'` default — the column is withheld from client write grants, or an insert/update guard rejects any non-`'draft'` value. Because no row can be promoted out of band, the spec `005` `v_approved_*` views can never surface a record that bypassed the review state machine.
- **FR-007 — Every change is audited.** Every create, edit, and delete of a market-data record writes exactly one `audit.write` row (spec `001`'s `audit_log`) in the same transaction as the change, recording who, what, which tenant, and when. This is the "history" the plan's P2.1 requires; no separate per-dimension `*_history` table is introduced.
- **FR-008 — Write access is limited by role.** Only Owner, Admin, and Analyst may create, edit, or delete market-data records; Viewer and Field Supervisor have read-only access to these dimensions. Field Supervisors contribute data only through field operations (spec `008`), never by direct dimension CRUD. The four RLS policies on every dimension table reflect this. **Amended 2026-12-28 (D78, D79, ADR 0020):** a Field Supervisor reads the approved records of their assigned regions and the regions below, their own submissions, and the approved catalogue. They may send in a branch, branch picture, offer or regional market share inside a region assigned with `can_submit`; it enters review as `submitted`. They correct only their own, on request, and never delete.
- **FR-009 — `market_share` names exactly one subject.** Each `market_share` row references exactly one of a company, a product, or a region through a typed, tenant-matched composite foreign-key column (`subject_company_id` / `subject_product_id` / `subject_region_id`); a row with zero or more than one subject set is refused. *(US7 scenario 4/5 isolation applies to the referenced subject.)*

## Success Criteria *(mandatory)*

Each criterion is measurable and verifiable against the delivered schema and API without reference to implementation internals.

- **SC-001 — Full traceability.** 100% of rows in every dimension record how they arrived (`manual`, `mapped`, or `ai`); every `ai` row carries a confidence value; every `mapped` or `ai` row carries a source locator whenever a source location applies. A catalogue sweep over all dimension tables finds no exception.
- **SC-002 — No unreviewed data surfaces.** Zero rows in any state other than `draft` can be created within this spec's surface; consequently, once spec `005`'s `v_approved_*` views exist, no row that bypassed the review path can appear in them.
- **SC-003 — Tenant isolation holds for every dimension.** A member of one tenant can read, write, or detect zero rows belonging to another tenant, by identifier and by listing, across all eleven dimensions; a cross-tenant lookup is byte-identical to an unknown-identifier response.
- **SC-004 — `tenant_id` never moves.** Zero market-data rows can have their `tenant_id` changed after insert.
- **SC-005 — Manual lifecycle for every dimension.** All eleven dimensions support manual create, edit, and delete, and every manual insert lands at `draft` — no path admits any other initial state.
- **SC-006 — Original-currency fidelity.** 100% of price rows retain the amount and currency originally entered; zero rows store a pre-converted base-currency amount.
- **SC-007 — Every change leaves an audit row.** 100% of create, edit, and delete operations on any dimension produce exactly one audit row in the same transaction; a change that commits without its audit row, or an audit row without its change, never occurs.
- **SC-008 — Write access matches role.** Across all eleven dimensions, zero write operations by a Viewer or Field Supervisor succeed; Owner, Admin, and Analyst writes succeed within their tenant. **Amended 2026-12-28 (D78, D79, ADR 0020):** zero Field Supervisor writes succeed outside a region assigned to them with `can_submit`, and every one that succeeds inside it enters review as `submitted`.

## Assumptions

- The foundation tenant boundary of spec `001` (tenant_id NOT NULL, composite unique keys, immutability triggers, four-policy RLS, catalogue coverage tests) is built and proven before any table in this spec is created.
- The `app.review_state` enum **type** is created by this spec as a prerequisite; its transition semantics, `app.transition_record()`, `record_reviews`, and the `v_approved_*` views are owned by spec `005` (P2.2).
- `uploads` and the tenant-matched foreign key `source_upload_id → uploads` arrive in spec `006` (P2.4–P2.5); within this spec `source_upload_id` is a nullable column and the only populated provenance path is `method = 'manual'`.
- The `user_assignments.location_*` CHECK from P0 is dropped by the spec `006` forward-only migration (D40) that adds `user_assignments`' composite FK to `locations`; they are part of the same D40 logical change, not separate migrations. Until spec `006` lands, `scope_type: "location"` returns `assignment_target_not_yet_supported` 422.

## Edge Cases

- A dimension row whose source has no applicable cell/row/page location may leave `source_locator` null even when `method` is `mapped` or `ai`.
- A `manual` record legitimately carries a null `source_upload_id`; this is the only populated provenance shape until spec `006`.
- A tenant with no `fx_rates` row for a price's currency: base-currency conversion (spec `005`+ view) has no rate and must not fabricate one; the original amount and currency always remain authoritative.
- At most one `companies.kind = 'own'` row per tenant; a second attempt is refused by the partial unique index.
- A `market_share` row with none, or more than one, of its `subject_company_id` / `subject_product_id` / `subject_region_id` set is refused by the exactly-one CHECK.
- A Viewer or Field Supervisor attempting a direct create, edit, or delete on any dimension is refused; a Field Supervisor's data entry flows only through field operations (spec `008`). **Amended 2026-12-28 (D78, D79, ADR 0020):** a Field Supervisor's record inside their regions is accepted as `submitted`; one outside is refused with `out_of_scope` 403.
- A `locations` row may carry a null `geom` (coordinates unknown); nearest-store matching simply skips stores without coordinates rather than failing.

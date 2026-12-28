# Phase 0 Research — Market Data Model and Provenance

**Feature**: `004-market-data-model` · **Date**: 2026-12-07 · **Plan**: [plan.md](./plan.md)

The Technical Context carried no open `NEEDS CLARIFICATION`: the spec's two clarification sessions
(2026-12-03 and 2026-12-07) resolved the substantive unknowns. This document records those
decisions in the Decision / Rationale / Alternatives form, plus the small number of technology-choice
questions the plan raised. Each decision cites the governing requirement or clarification.

---

## R1 — Polymorphic `market_share` subject

- **Decision**: Replace the single `subject_id uuid` + `subject_type text` with **three typed nullable
  columns** — `subject_company_id`, `subject_product_id`, `subject_region_id` — each a tenant-matched
  composite FK to `companies` / `products` / `regions` `(tenant_id, id)`, with a table CHECK that
  **exactly one** is non-null. (spec clarification 2026-12-07; FR-004, FR-009)
- **Rationale**: FR-004 / Principle I require every tenant-owned reference to be a declarative
  tenant-matched composite FK. A single polymorphic column cannot carry one, so cross-tenant integrity
  would rest on trigger logic instead of the schema. Typed columns make each reference a real FK the
  database enforces, and the CHECK keeps the "exactly one subject" invariant visible.
- **Alternatives considered**: (a) keep `subject_id` + `subject_type`, validate with a trigger —
  rejected: moves a tenant-isolation guarantee out of the schema into imperative code, against
  Principle I's intent. (b) restrict `market_share` to company subjects only — rejected: narrows a
  dimension the briefs (FB-002/003) expect to describe products and regions too.

## R2 — `locations` geospatial field

- **Decision**: `locations` carries `geom geography(Point,4326) NULL` (PostGIS) for store coordinates;
  a GiST index on `geom`. (spec clarification 2026-12-07; plan P2.1 "locations (PostGIS)")
- **Rationale**: The plan explicitly lists PostGIS for `locations`, and the field-photo nearest-store
  match (P2.5/spec `008`) needs spatial distance queries. `geography` (not `geometry`) gives correct
  metre distances on WGS84 without choosing a projection. Nullable because coordinates may be unknown.
- **Alternatives considered**: (a) plain `latitude`/`longitude numeric` — rejected: loses spatial
  indexing and distance operators, and diverges from the plan's PostGIS intent. (b) defer geometry to
  a later spec — rejected: the column is cheap now and avoids a second migration touching the table.

## R3 — Per-record change history

- **Decision**: History is the existing **`audit_log`**, not a new table. Every create, edit and
  delete on a dimension writes exactly one `audit.write(...)` row in the **same transaction** as the
  change. No per-dimension `*_history` table. (spec clarification 2026-12-07; FR-007; Principle VI)
- **Rationale**: Principle VI already mandates an append-only audit of security-relevant changes, and
  `audit.write` (spec `001`) runs in-transaction so a committed change always has its row. Reusing it
  satisfies the plan's "history trigger" intent (P2.1) without a second, parallel mechanism (Principle
  VII, Simplicity). Field-level "what changed" reconstruction, if ever needed, reads the ordered audit
  rows plus the row's current state.
- **Alternatives considered**: dedicated temporal `*_history` tables populated by trigger — rejected
  for this spec: doubles the table count and test surface for a need no current requirement states;
  can be added later forward-only if an FB demands full field-level time travel.

## R4 — `review_state` enum type vs. its state machine

- **Decision**: Spec `004` creates the **`app.review_state` enum type** (seven values: `draft`,
  `submitted`, `under_review`, `correction_requested`, `resubmitted`, `approved`, `rejected`) and the
  `review_state app.review_state NOT NULL DEFAULT 'draft'` column on every dimension. The transitions,
  `app.transition_record()`, `record_reviews`, and the `v_approved_*` views are **spec `005`**. (spec
  clarification 2026-12-03; FR-006; Constitution Principle X)
- **Rationale**: A column cannot reference a type that does not yet exist, and `004` (fourth) runs
  before `005` (fifth). Splitting "type now, behaviour next" keeps the migration order forward-only
  and lets `004`'s tables compile while `005` owns the write path.
- **Alternatives considered**: create the whole state machine in `004` — rejected: pulls spec `005`'s
  scope forward and couples two feature specs. Use a plain `text` column with a CHECK — rejected:
  loses type safety and the shared enum the transition function validates against.

## R5 — Preventing premature `approved`

- **Decision**: Until spec `005` installs the transition logic, clients MUST NOT set `review_state`
  to anything but the `draft` default: `review_state` is **withheld from client column write grants**,
  and an insert/update guard rejects any non-`draft` value. (FR-006; Principle V "no approved on insert")
- **Rationale**: Column-level grants are the primary control (a client simply cannot write the
  column); the guard is defence-in-depth for any security-definer path. Together they guarantee the
  spec `005` `v_approved_*` views can never surface an out-of-band record.
- **Alternatives considered**: rely on RLS policy alone — rejected: RLS governs rows, not columns, so
  it cannot stop an UPDATE of `review_state` on a row the caller may legitimately edit.

## R6 — Provenance FK to `uploads` (not yet existing)

- **Decision**: `source_upload_id uuid NULL` is created now with **no foreign key**; the tenant-matched
  composite FK to `uploads` is added by the spec `006` migration that creates `uploads`, forward-only.
  (spec clarification 2026-12-03; FR-004)
- **Rationale**: `uploads` is spec `006` (P2.4) and runs after `004`. Forward-only migrations forbid a
  FK to a table that does not exist. Until `006`, the only populated provenance path is
  `method = 'manual'` with a null `source_upload_id`; the `mapped`/`ai` paths are exercised once `006`
  lands. This mirrors D40's deferred `locations` FK on `user_assignments`.
- **Alternatives considered**: create a stub `uploads` table in `004` — rejected: spec `006` owns that
  table's shape; a stub would either be wrong or pull `006`'s scope forward.

## R7 — Write-access role set and the four RLS policies

- **Decision**: Owner, Admin and Analyst may create/edit/delete every dimension; Viewer and Field
  Supervisor are read-only here. Field Supervisors contribute data only through field operations (spec
  `008`), never by direct dimension CRUD. The four policies and the column grants encode this. (spec
  clarification 2026-12-07; FR-008; Principle X)
- **Rationale**: Aligns with `docs/architecture/roles-and-permissions.md`'s matrix and keeps the
  dimension write path narrow. Field submissions are a reviewed, scoped flow in spec `008`, distinct
  from an Analyst typing a correction.
- **Alternatives considered**: Owner/Admin only — rejected: contradicts US8's Analyst actor. Include
  Field Supervisor writing in-scope directly — rejected: conflates field submission (spec `008`) with
  dimension authoring and would need scope logic this spec does not own. *Reversed on 2026-12-28 by
  the product owner (D79, ADR 0020), once that scope logic existed.*

## R8 — FX rates as a dimension; conversion is a downstream view

- **Decision**: `fx_rates` is a tenant-owned dimension in `004` with `currency`, `rate_to_base`,
  `valid_from`, unique `(tenant_id, currency, valid_from)`. Prices store original amount + currency
  only; the `v_prices_base_currency` view that applies the rate is spec `005`+. (spec clarification
  2026-12-03; FR-005; D5)
- **Rationale**: Keeping money in its original currency and converting read-only at the view avoids
  storing a stale derived amount. A tenant maintains its own rates, so the table is tenant-scoped.
- **Alternatives considered**: store a pre-converted base amount — rejected by FR-005 (stale and
  lossy). A global (non-tenant) rate table — rejected: rates are tenant-maintained (D5).

## R9 — Numeric precision for money (plan-raised, low impact)

- **Decision**: Money amounts are stored as **unconstrained `numeric`**, with the limit enforced
  rather than declared: API entry points reject an amount with more than four decimal places or
  more than 18 total digits *before* storage, and table CHECKs (`scale(amount) <= 4`, the 18-digit
  length test, and finite bounds) stop a direct write doing the same. Share/confidence keep their
  bounded forms (`numeric` fraction 0–1 for `market_share.value`, `numeric(3,2)` for `confidence`).
  Currency is `char(3)`/`text` constrained to `^[A-Z]{3}$` (ISO 4217). See `data-model.md` §4.4.
- **Rationale**: A declared `numeric(18,4)` **rounds** an over-precise input silently on the way in,
  which FR-005 forbids — the original value must be retained or the write refused, never quietly
  altered. Unconstrained storage plus an explicit pre-storage check makes the rejection visible and
  keeps the stored value exactly as submitted. Four fractional digits still cover sub-unit
  currencies and FX precision; the 18-digit ceiling leaves headroom.
- **Alternatives considered**: `numeric(18,4)` — rejected: silent rounding conflicts with FR-005's
  original-value guarantee. `money` type — rejected: locale-dependent, no multi-currency.

---

## Resolved unknowns

All Technical Context items are concrete; no `NEEDS CLARIFICATION` remains. Downstream ownership is
explicit: review state machine and `v_approved_*` → spec `005`; uploads/parsers → spec `006`; AI
extraction → spec `007`; field operations → spec `008`; research-project narrowing → spec `009`.

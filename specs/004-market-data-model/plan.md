# Implementation Plan: Market Data Model and Provenance

**Branch**: `004-market-data-model` | **Date**: 2026-12-07 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/004-market-data-model/spec.md`

## Summary

Spec `004` builds the **market-data schema** — the P2.1 work package of the implementation plan: the
`companies` registry plus eleven dimension tables (products, features, prices, market_share, revenue,
reviews, messaging, headcount, locations, store_images, fx_rates), each tenant-owned, each carrying
the shared provenance block and a `review_state` that defaults to `draft` and can never be set to
`approved` from a client. Every table is created on top of the proven foundation (spec `001`): a
non-null `tenant_id`, four-policy RLS, an immutable `tenant_id`, tenant-matched composite foreign
keys, and a pgTAP file. The feature also creates the `app.review_state` enum **type** (its state
machine is spec `005`), the `fx_rates` dimension (its conversion view is spec `005`+), and a manual
CRUD API surface for every dimension (Owner/Admin/Analyst write, Viewer/Field-Supervisor read).

Technical approach: forward-only Supabase migrations continuing after the foundation set, authored in
a fixed logical order (enum type → `companies` → dimensions that reference it → `fx_rates` →
`locations` with PostGIS); pgTAP written first and failing; FastAPI routers behind the frozen-then-
extended OpenAPI contract; `audit.write` invoked in the same transaction as every change to satisfy
the provenance/history requirement without a separate history table.

## Technical Context

**Migration slots (T001, recorded 2026-12-09)**: `npm run db:check` verified OK — the foundation set
ends at `0014_foundation_auth_throttle.sql`, so this spec's forward-only set is **`0015`–`0022`**:
`0015_market_data_enums` (T004), `0016_market_data_companies` (T006), `0017_market_data_products`
(T008), `0018_market_data_pricing` (T010), `0019_market_data_signals` (T012), `0020_market_data_fx_rates`
(T014), `0021_market_data_locations` (T016), `0022_market_data_store_images` (T018). Prerequisite
verification also passed: the foundation migrations apply clean from empty (`supabase db reset`),
the pgTAP harness loads and the whole foundation suite is green (12 files, 132 tests), and PostGIS
3.3.7 is available in the local/dev stack for `locations.geom` (M7 enables it in-migration).

**Language/Version**: SQL / PL/pgSQL on Postgres 17; Python 3.15 (fall back to 3.14 if a dependency
lacks 3.15 wheels) for the API surface.

**Primary Dependencies**: Supabase Postgres 17 with **PostGIS** (for `locations.geom`), pg_trgm,
pg_cron, pgmq; FastAPI, Pydantic v2, asyncpg; pgTAP for schema/RLS proofs.

**Storage**: Supabase Postgres (`eu-central-1`). Store-image binaries live in a private Storage
bucket introduced by spec `006`; this spec stores only the `store_images.url` reference column.

**Testing**: pgTAP (schema, RLS, composite-FK, immutability, no-approved-on-insert, audit) authored
by Claude Code and failing first; pytest for the dimension CRUD routers.

**Target Platform**: Linux containers on Bunny Magic Containers (Frankfurt); Supabase managed Postgres.

**Project Type**: Web service — monorepo backend (`apps/api`, `packages/py-core`) plus the database
(`supabase/`). No frontend in this spec (market-data UI is spec `009`).

**Performance Goals**: No user-facing latency target originates here. Every access path carries a
leading `(tenant_id, …)` index (house rule 7); the analysis p95 < 800 ms target is downstream (spec
`010`) and reads only the `v_approved_*` views.

**Constraints**: Tenant isolation is non-negotiable (Principle I); migrations are forward-only
(Principle VIII); no code path may write an `approved` record on insert (Principle V); every
tenant-owned reference is a tenant-matched composite FK (Principle I); the provenance FK to `uploads`
and the drop of `user_assignments`' location CHECK are added by later specs, forward-only (D40).

**Scale/Scope**: 1 registry table + 11 dimensions + 1 enum type. Staging seed target is 20
competitors and ~50k records (plan P2.10); the schema and indexes are sized for that.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | How this feature complies | Verdict |
|---|---|---|
| **I. Tenant Isolation** | Every dimension carries `tenant_id NOT NULL`, `UNIQUE (tenant_id, id)`, four-policy RLS, the immutability trigger, and tenant-matched composite FKs (incl. `market_share`'s three typed subject FKs). A pgTAP file proves A-cannot-see-B per table. `anon` keeps no privilege (foundation baseline holds). | PASS |
| **II. Spec-Driven Development** | This plan is the `/speckit-plan` step; spec clarified first; tasks and analyze follow. | PASS |
| **III. Test-First Quality Gates** | pgTAP for every table/RLS/trigger is written and failing before DDL; pytest for routers. | PASS |
| **IV. Bilingual & RTL** | No user-facing strings are introduced by this backend/schema spec; market-data values are stored verbatim in their source language. The UI that renders them is spec `009` and owns i18n. | PASS (N/A here) |
| **V. Data Provenance & HITL AI** | The shared provenance block (`method`, `confidence`, `source_upload_id`, `source_locator`) is on every dimension; `review_state` defaults to `draft` and no client path can set `approved` (FR-006); only `v_approved_*` (spec `005`) feeds downstream. No LLM calls in this spec. | PASS |
| **VI. Security & Privacy** | Every create/edit/delete writes one `audit.write` row in-transaction (FR-007); store-image binaries are reached only via signed URLs (spec `006`); residency unchanged. | PASS |
| **VII. Simplicity** | Postgres only; no new infrastructure. History is reused `audit_log`, not a new mechanism. | PASS |
| **VIII. Observable & Recoverable** | Forward-only migrations continuing after the foundation set; audit trail on every change; no dashboard edits, no down-migration. | PASS |
| **IX. Accountable AI-Assisted Implementation** | Migrations, RLS, security-definer functions and the **pgTAP suite** are authored by Claude Code and never delegated; dimension CRUD router bodies go to Qwen Code behind this contract and schema, with failing tests first. | PASS |
| **X. Scope & Approval Integrity** | `review_state` is writable only through the transition function (spec `005`); self-approval ban and Field-Supervisor restrictions live there; this spec only fixes the `draft` default and the write-role set (Owner/Admin/Analyst). | PASS |

**Result**: No violations. Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/004-market-data-model/
├── plan.md              # This file (/speckit-plan)
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output (sql-interface.md, http-api.md, README.md)
├── checklists/
│   └── requirements.md  # Spec-quality checklist (from /speckit-specify)
└── tasks.md             # Phase 2 output (/speckit-tasks — NOT created here)
```

### Source Code (repository root)

```text
supabase/
├── migrations/          # P2.1 market-data migrations, forward-only, after the foundation set
│                        #   enum type → companies → products → dependent dimensions
│                        #   → fx_rates → locations (PostGIS)
└── tests/               # pgTAP: per-dimension RLS, composite-FK, tenant_id immutability,
                         #   no-approved-on-insert, market_share exactly-one-subject, audit-on-change

apps/api/src/api/
├── routers/
│   ├── companies.py     # companies registry CRUD
│   └── records.py       # generic dimension CRUD (all eleven dimensions) + fx_rates
└── deps/                # reuses active_tenant / require_role from spec 001 (P1.2)

packages/py-core/
├── domain/
│   └── market_data.py   # dimension registry, provenance value objects, method/review_state enums
└── repositories/
    └── market_data.py   # tenant-scoped repositories (extend repositories/base.py from spec 001)

contracts/               # OpenAPI: new market-data endpoints tagged draft until tables+RLS exist
```

**Structure Decision**: Reuses the spec `001` monorepo layout. The database work lands in
`supabase/migrations/` and `supabase/tests/` (Claude Code, never delegated); the CRUD surface lands
in `apps/api` and `packages/py-core` behind the contract in `contracts/`. No new top-level directories.

## Complexity Tracking

> No Constitution Check violations. Two cross-spec ordering facts are recorded here for traceability
> (they are forward-only sequencing, not principle violations):

| Item | Why | Handling |
|---|---|---|
| `app.review_state` enum **type** created in spec `004`, its state machine in spec `005` | A column cannot reference a type that does not exist, and `004` (fourth) runs before `005` (fifth) | `004` creates only the type and the `review_state … default 'draft'` columns; `005` owns transitions, `app.transition_record()`, and `v_approved_*` |
| `source_upload_id` FK to `uploads`, and the drop of `user_assignments` location CHECK, deferred to spec `006` | `uploads` does not exist until spec `006` (P2.4) | `004` creates `source_upload_id` nullable with no FK; `006` adds the tenant-matched FK forward-only (same pattern as D40's `locations` FK) |
| **`review_state` read visibility deferred to spec `005`** | `roles-and-permissions.md` §2 rule 3 binds Viewers to approved data only, but `004` has no state machine and no `v_approved_*` views to narrow against; `005` owns both | `004`'s `select` policies stay `app.is_member(tenant_id)` — tenant isolation, not state filtering. `005` layers the approved-only read on top and updates `280_market_data_isolation`'s Viewer assertion in the same change. Recorded in `contracts/sql-interface.md` §4 and §7 |
| **Field Supervisor region/store scope deferred to spec `008`** | It needs the `app.in_assigned_scope` body `008` replaces, the locations model `008` introduces, and a decision on a Field Supervisor seeing their own submissions — none of which exist here | `004` does not narrow scope and does **not** modify `app.in_assigned_scope`, whose P0 body is frozen by design. `008` owns the body and the scoped read. Recorded in `contracts/sql-interface.md` §4 and §7. **Resolved 2026-12-28 by migration `0074` (ADR 0020)**, ahead of `008` |

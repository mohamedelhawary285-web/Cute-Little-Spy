# Implementation Plan: Review Lifecycle and Approved Views

**Branch**: `005-review-lifecycle` | **Date**: 2026-12-09 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/005-review-lifecycle/spec.md`

## Summary

Spec `005` turns the `review_state` column spec `004` created into a governed lifecycle: one
transition function is the only writer of `review_state` after insert (a trigger refuses direct
updates), validating the transition against the approved matrix, the actor's current role, the
no-self-approval ban (submitter or last editor cannot approve or reject) and field-sourced scope —
and writing one review entry plus one audit entry per accepted transition in the same transaction.
It delivers the reviewer-facing queue read surface with bulk approval by confidence for AI records,
the two approved-edit policies (`reopen_review` default, `allow_with_audit` for Admin/Owner with a
mandatory reason) backed by version history, the optional per-tenant auto-approval (off by default,
Owner-only, AI records above the tenant's threshold on listed dimensions, entries attributed to the
system), and the approved-only read surface every official figure consumes: one approved view per
reviewable dimension filtered to approved, non-archived rows, plus the base-currency price view that
converts each approved price at the exchange rate effective on its own date.

Technical approach: forward-only Supabase migrations continuing after spec `004`'s set (`0023`+),
authored in a fixed logical order (tenant settings + company archive flag → review entry and version
tables → the transition function and the immutability trigger → the approved views → the queue and
conversion views); pgTAP written first and failing per the constitution's quality gate; FastAPI
routes behind the extended contract; the lifecycle's promotion entry path (field observation →
prices) is spec `008`'s and is not implemented here.

## Technical Context

**Migration slots (recorded 2026-12-09; CORRECTED 2026-12-10)**: the original record read `0023`-`0027`,
taken when spec `004`'s set (ending at `0022_market_data_store_images.sql`) was the newest. Spec `010`'s
schema and function set has since taken `0023`-`0027`, so this spec's forward-only set is **`0028`-`0033`**:

| Migration | Task |
|---|---|
| `0028_review_tenant_settings` | T005 |
| `0029_review_tables` | T007 |
| `0030_review_transition` | T010 |
| `0031_review_views` | T012 |
| `0032_review_approved_only_reads` | T033 (Phase 9) |
| `0033_review_queue_view` | T014 |

`scripts/check_migrations.py` enforces the ordering. Note also that `data-model.md` §2 and
`contracts/sql-interface.md` §1 list `auto_approve_enabled` and `ai_confidence_threshold` as additions:
migration `0005` already created both, along with `approved_edit_policy`, so `0028` adds only
`auto_approve_dimensions` and `companies.archived_at`. The design is unchanged -- every setting it names
is present -- but re-adding an existing column would fail the migration outright.

**Language/Version**: SQL / PL/pgSQL on Postgres 17; Python 3.15 (fall back to 3.14) for the API
surface.

**Primary Dependencies**: Supabase Postgres 17; pgTAP for the transition-matrix, self-approval,
staleness and view-purity proofs; the spec `001` audit path (`audit.write`) and role helpers
(`app.has_role`, `app.is_member`); the spec `004` dimension tables, `review_state` type and guards
this spec replaces.

**Testing**: pgTAP authored first and failing — the transition matrix (every legal and illegal
pair), the self-approval sweep across the three deciding roles on first submission and
resubmission, the Field-Supervisor refusals, the approved-edit policies' view visibility, the
auto-approval defaults and boundaries, and the approved-view purity sweep (pending and archived
seeds must not leak). pytest for the queue, transition and approved-edit routes.

**Target Platform**: unchanged from spec `004` — Linux containers, Supabase managed Postgres.

**Project Type**: monorepo backend (`apps/api`, `packages/py-core`) plus the database; no frontend
in this spec (the review screen is a later feature; spec `010` links to the queue route delivered
here).

**Performance Goals**: no user-facing latency target originates here; every access path keeps its
leading `(tenant_id, …)` index.

**Constraints**: Principle V is the core — only approved data reaches official figures, through the
approved views; migrations are forward-only (VIII); the audit trail is append-only and shared
(spec `001`), so this spec never writes it directly — it goes through `audit.write` with actions
from the registry (V/VI); no new infrastructure (VII).

## Constitution Check

| Principle | How this feature complies | Verdict |
|---|---|---|
| **I. Tenant Isolation** | The review entry and version tables are tenant-owned with the nine house rules; the transition function verifies membership and role at call time; the approved views are tenant-scoped by construction (they select from tenant-owned tables through the caller's RLS session). | PASS |
| **II. Spec-Driven Development** | This plan is the `/speckit-plan` step for a spec whose every open question was closed by documents of record (ADR 0005, `data-lifecycle.md` §1–§7). | PASS |
| **III. Test-First Quality Gates** | Every pgTAP file is written and failing before the DDL or function it proves; pytest before router bodies. | PASS |
| **IV. Bilingual & RTL** | No user-facing strings are introduced; transition reasons are tenant-supplied text stored verbatim. | PASS (N/A here) |
| **V. Data Provenance & HITL AI** | The feature IS the provenance gate: nothing reaches an official figure without a second person or an explicitly enabled, system-attributed auto-approval; `allow_with_audit` edits are captured with reason. No LLM calls here. | PASS |
| **VI. Security & Privacy** | Every transition and approved-record edit/delete writes `audit.write` rows in the same transaction with registry actions; the review-entry and version tables are read-only for clients (grants withheld, policies deny writes). | PASS |
| **VII. Simplicity** | Postgres only; the lifecycle reuses the shared audit path and the existing `review_state` type — no new queue infrastructure, no new tables beyond the review entry and version log. | PASS |
| **VIII. Observable & Recoverable** | Forward-only migrations; every state change is audited; no down-migrations. | PASS |
| **IX. Accountable AI-Assisted Implementation** | Migrations, the security-definer transition function and the pgTAP suite are Claude Code, never delegated; route bodies go to Qwen Code behind the contract with failing tests first. | PASS |
| **X. Scope & Approval Integrity** | This spec owns the self-approval ban and the role matrix for review — the two things spec `004` deliberately reserved (its draft-only guard is removed here, replaced by the immutability trigger). | PASS |

**Result**: No violations. Complexity Tracking records two cross-spec sequencing facts below.

## Project Structure

### Documentation (this feature)

```text
specs/005-review-lifecycle/
├── plan.md                 # This file
├── research.md             # Phase 0 output
├── data-model.md           # Phase 1 output
├── quickstart.md           # Phase 1 output
├── contracts/              # Phase 1 output (sql-interface.md, http-api.md, README.md)
└── tasks.md                # Phase 2 output
```

### Source Code (repository root)

```text
supabase/
├── migrations/             # 0023–0027: settings/archive → review tables → transition
│                           #   function + immutability trigger → approved views → queue view
└── tests/                  # pgTAP: transition matrix, self-approval, staleness visibility,
                            #   auto-approval boundaries, approved-view purity, conversion dates

apps/api/src/api/
├── routers/reviews.py      # POST transition, GET queue, bulk approve, approved-edit + delete
└── problems.py             # extends the §8 map with the two reserved slugs (now implemented)

packages/py-core/src/py_core/
├── domain/reviews.py       # the lifecycle matrix, the two approved-edit policies as value objects
└── repositories/reviews.py # tenant-scoped queue/transition repositories

contracts/                  # OpenAPI: review routes tagged draft until tables + RLS exist
```

**Structure Decision**: Reuses the spec `001`/`004` monorepo layout unchanged. The database work
lands in `supabase/`; the review surface lands in `apps/api` behind the contract in `contracts/`.
No new top-level directories.

## Complexity Tracking

> No Constitution Check violations. Two cross-spec ordering facts, recorded for traceability:

| Item | Why | Handling |
|---|---|---|
| Spec `004`'s `app.tg_review_state_draft_only()` guard is **dropped** here | Its rule ("clients may never move review_state out of draft") is superseded by the stronger rule ("only the transition function moves review_state at all"); both cannot be attached at once | The drop and the immutability trigger land in the SAME migration (`0025`), so no window exists where review_state is writable by clients |
| `companies` gains an archive flag here, not in spec `004` | The approved views must exclude archived companies (FR-012), and `companies` is on `origin/main`-independent forward-only territory already extended by `004` — a new column is a new forward-only migration, never an edit | `archived_at` is added by `0023` alongside the tenant settings, forward-only |

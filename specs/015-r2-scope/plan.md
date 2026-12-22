# Implementation Plan: R2 Scope — MVP Completion

**Branch**: `015-r2-scope` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/015-r2-scope/spec.md`

## Summary

R2 adds sales and campaign records, six analysis views, a gap list, record history and an ownership screen. The work extends what specs `004`, `005` and `010` already ship: the market-data registry, the review process and the snapshot engine. Six of the eleven stories can be built now. The other five wait for R1 specs that are not written, or for decision A11.

## Technical Context

**Language/Version**: Python 3.15 target, 3.14 floor; TypeScript strict; SQL and PL/pgSQL on Postgres 17

**Primary Dependencies**: FastAPI, Pydantic v2, asyncpg; Next.js 16.5.1, React 19.3.1, next-intl, Tailwind v4, Recharts 3.11.3. New: MapLibre GL, PMTiles, Protomaps basemap styles and the Arabic text plugin (research R11)

**Storage**: Supabase Postgres with PostGIS and pgmq. One static map file in Frankfurt

**Testing**: pgTAP, pytest, Vitest, Playwright with axe-core, k6

**Target Platform**: Linux containers; current desktop and tablet browsers

**Project Type**: Web application with API, worker and shared Python package

**Performance Goals**: Each analysis view readable in under 2 seconds (SC-001)

**Constraints**: Forward-only migrations; figures from approved data only; English and Arabic; dark and light

**Scale/Scope**: 20 competitors and 50,000 approved records per tenant; 3 new record types, 6 views, 10 screens

No NEEDS CLARIFICATION items remain. Map library compatibility is proven by a task before screens depend on it.

## Constitution Check

*Checked before research and again after design. Result: pass once T080 amends Principle IX; two items in Complexity Tracking.*

| Principle | How the design meets it |
|---|---|
| I. Tenant isolation | New tables follow the house rules with four policies each. Aggregates run as the caller; `app.analysis_compute` keeps its guard |
| II. Spec-driven | spec → plan → tasks, then `/speckit-analyze` before any code |
| III. Test-first | Every story starts with failing tests. P1 stories get Playwright tests in both languages. Interactive components get Vitest tests, and `py-core` domain and service changes get unit tests |
| IV. Bilingual and RTL | `contracts/ui-contract.md` §4 |
| V. Provenance and review | New records enter review as drafts and carry provenance. Views read `v_approved_*` only |
| VI. Security | Three-layer authorization on every route. The map makes no third-party requests |
| VII. Simplicity | No new service or queue. The hosted map file needs a decision record |
| VIII. Observable | Snapshots keep the existing states, retries and error display |
| IX. Accountability | **Needs an amendment (T080).** The implementer model drafts all code, including migrations and policies. Claude Code writes pgTAP and reviews and fixes every change. No database work starts before the amendment merges |
| X. Approval integrity | Draft edits are recorded, so the ban on approving a record you last edited is enforced for them too |

## Story Status

| Story | Status |
|---|---|
| US1 Sales, US2 Campaigns, US3 Analysis views, US6 Positioning map, US7 Gap list | Build now. File import waits for spec `006`; export waits for spec `012` |
| US9 History and ownership | Build now, except monthly usage (spec `013`) and emails (spec `002`) |
| US4 AI insights | Deferred: needs `007` |
| US5 Project workspace | Deferred: needs `009` |
| US8 Report builder | Deferred: needs `012` |
| US11 AI tuning | Deferred: needs `007` and `013` |
| US10 Scheduled reports | Not planned unless A11 approves it |

### Accepting P1 before `006` and `012`

US1, US2 and US3 can be accepted without file import (part of FR-012) and without CSV and XLSX export (FR-011). T076 and T077 stay open, and **R2 itself is not complete until both are done**. The project filter waits for spec `009` in the same way (T081).

### Deferred stories

Their data models and contracts are deliberately not written here, because they would guess at tables those specs own. When an upstream spec is implemented, re-run `/speckit-plan` and `/speckit-tasks` for the stories it unblocks.

## Project Structure

### Documentation (this feature)

```text
specs/015-r2-scope/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── http-api.md
│   ├── sql-interface.md
│   └── ui-contract.md
├── checklists/requirements.md
└── tasks.md
```

### Source Code (repository root)

```text
supabase/
├── migrations/              # 0058 onward, one concern per file
└── tests/                   # 500 onward
packages/py-core/src/py_core/
├── domain/market_data.py    # dimension registry: three new entries
├── repositories/            # market_data.py, analysis.py, history.py (new)
└── services/market_data_service.py
apps/api/src/api/
├── routers/                 # analysis.py, records.py, market_data.py, history.py and categories.py (new)
└── schemas/                 # analysis.py, market_data.py, history.py (new)
apps/api/tests/              # contract/, integration/, unit/
apps/web/
├── app/[locale]/app/        # analysis/, competitors/[id]/, records/, admin/
├── src/components/          # analysis/, records/, map/
├── messages/                # en.json, ar.json
└── e2e/
contracts/                   # frozen OpenAPI and stable list
packages/api-client/         # generated client
```

**Structure Decision**: Keep the existing monorepo layout. The worker needs no new job: `compute_analysis` already calls `app.analysis_compute` for any view.

## Migration Sequence

| File | Contents |
|---|---|
| `0058_r2_enum_values.sql` | New enum values and types, committed before use |
| `0059_product_categories.sql` | Categories, sync trigger, backfill |
| `0060_period_labels.sql` | Label function and checks |
| `0061_market_share_segment.sql` | Segment on shares; category filter and largest segment in existing aggregates |
| `0062_revenue_company_basis.sql` | Company-level revenue, basis, base-currency view |
| `0063_sales_estimates.sql` | Table and review registration |
| `0064_campaigns_promotions.sql` | Tables and review registration |
| `0065_analysis_views_r2.sql` | Review date, four US3 aggregates, dependencies, dispatch, triggers |
| `0066_analysis_positioning.sql` | Positioning aggregate and dispatch |
| `0067_draft_edit_history.sql` | Draft-edit versions |
| `0068_analysis_gaps.sql` | Gap aggregate and dispatch |

Numbers are the next free ones on 2026-12-22. If another branch merges first, renumber before pushing.

## Risks

| Risk | Response |
|---|---|
| The `0062` backfill updates approved rows | Disable user triggers inside that transaction only, and test that row counts, states and `updated_at` are unchanged |
| Six more views raise recompute load after each approval | Measure with the scale seed; the queue already removes duplicates |
| 36-period trends are slow | One grouped scan per measure; measured before the screen is built |
| R1 is due on 4 February with six specs unwritten | Those specs come first; only the foundation here (including A30) helps R1 |

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| A storage location for the map file (Principle VII) | The branch map needs a background map without telling an outside service where customers look | A hosted tile service was declined by the product owner; a map with no background makes locations hard to read |
| Database code drafted by the implementer model (Principle IX) | Product owner's decision of 2026-12-22 | Claude Code writing all database code was declined. Safeguards: pgTAP written first by Claude Code, line-by-line review, and no database task before T080 |

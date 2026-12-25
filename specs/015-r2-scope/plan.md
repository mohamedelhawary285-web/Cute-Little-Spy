# Implementation Plan: R2 Scope — Products, Branches and Campaigns

**Branch**: `015-r2-scope` | **Date**: 2026-12-22, rewritten 2026-12-24 | **Spec**: [spec.md](./spec.md)

## Summary

R2 adds pages for competitors' products and prices, branches with pictures, and campaigns, and a dashboard that summarises them. Products, prices, branches and pictures already have tables and an API from spec `004`. The new storage is campaigns, promotions and picture files. Sales work was removed (ADR 0018).

## Technical Context

**Language/Version**: Python 3.15 target, 3.14 floor; TypeScript strict; SQL and PL/pgSQL on Postgres 17

**Primary Dependencies**: FastAPI, Pydantic v2, asyncpg; Next.js 16.5.1, React 19.3.1, next-intl, Tailwind v4, Recharts 3.11.3. New: MapLibre GL and PMTiles (research R11); Pillow in the API (research R17)

**Storage**: Supabase Postgres with PostGIS and pgmq. One private picture bucket (D70). One static map file in Frankfurt (D64)

**Testing**: pgTAP, pytest, Vitest, Playwright with axe-core, k6

**Performance Goals**: Pages readable in under 2 seconds; dashboard LCP at most 2.5 seconds (SC-001)

**Constraints**: Forward-only migrations; figures from approved data only; English and Arabic; dark and light

**Scale/Scope**: 20 competitors and 50,000 approved records per tenant; 2 new record types, 6 screens

## Constitution Check

*Result: pass; two items in Complexity Tracking.*

| Principle | How the design meets it |
|---|---|
| I. Tenant isolation | New tables follow the house rules with four policies each. Picture files are readable only through their row's policy |
| II. Spec-driven | Spec, plan and tasks were rewritten before more code, and `/speckit-analyze` ran again (T090) |
| III. Test-first | Every story starts with failing tests, and P1 stories have Playwright tests in both languages |
| IV. Bilingual and RTL | `contracts/ui-contract.md` §4 and §6 |
| V. Provenance and review | New records enter review as drafts. Figures read `v_approved_*` only |
| VI. Security | Three-layer authorization on every route. Pictures are checked by content. The map makes no third-party requests |
| VII. Simplicity | No new service or queue. Pages read live data, with no new snapshot view |
| VIII. Observable | Uploads log their outcome without file contents |
| IX. Accountability | The implementer model drafts code. Claude Code writes pgTAP and role tests first, then reviews and fixes |
| X. Approval integrity | The last editor of a pending record cannot approve it (research R13, `0062`, A36). Its history page stays parked |

## Story Status

| Story | Status |
|---|---|
| US12 Products and prices | Built. MVP |
| US13 Branches and pictures | Built. The map file is not uploaded yet (T051) |
| US2 Campaigns and promotions | Built |
| US14 Dashboard | Built |
| US1, US3 to US11 | Parked. See spec, Parked stories |

File import (spec `006`) and export (spec `012`) are blocked tasks. **R2 is not complete until both are done** or the product owner removes them.

## Source Code

```text
supabase/migrations/         # 0058 to 0067, one concern per file
supabase/tests/              # 500 to 540
packages/py-core/src/py_core/{domain,repositories,services}/   # repositories/price_lists.py
apps/api/src/api/routers/    # categories.py, products.py, branches.py, pictures.py, market_summary.py
apps/api/src/api/            # picture_files.py: cleaning, storing and signing pictures
apps/web/app/[locale]/app/   # (dashboard)/, competitors/
apps/web/src/components/     # records/, map/, brand/
apps/web/src/lib/records/    # reading, form values, server actions, formats
apps/web/design/tokens.json  # the D69 palette
```

## Migration Sequence

| File | Contents |
|---|---|
| `0058` to `0061` | Enum values, product categories, period labels, market share by segment (Phase 2) |
| `0062_draft_edit_history.sql` | The last editor of a pending record cannot approve it (T123) |
| `0063_price_steps.sql` | Price source, `app.tenant_today`, price-step view |
| `0064_branch_pictures.sql` | Pictures on branches, `app.branch_distances` |
| `0065_picture_storage.sql` | Private bucket and its policies |
| `0066_campaigns_promotions.sql` | Tables and review registration |
| `0067_market_summary.sql` | Dashboard figures |

The earlier `0062` and `0063` (company revenue, sales estimates) were never pushed and are deleted, and their numbers were used again. If another branch merges first, renumber before pushing.

## Risks

| Risk | Response |
|---|---|
| A picture is readable by another tenant or before approval | The file's policy follows its row. Those tests were written first and pass (T105) |
| Upload needs a storage key in the API | Claude Code wrote that part. The key stays in the server environment and is never logged |
| Live figures are slow at 50,000 records | Measured with the scale seed: every page under 2 seconds, with no cache (`quickstart.md`, Performance) |
| The new palette changes the existing comparison page | Colours changed in one place (T094), and the visual and accessibility tests passed again |
| R1 is due on 4 February with six specs unwritten | Those specs come first |

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| A storage location for the map file | The branch map needs a background without telling an outside service where customers look | A hosted tile service was declined; a map with no background makes locations hard to read |
| A picture bucket before spec `006` | Branch pictures are one of the three things the product tracks | A web address typed by hand stores no picture, and the other site can change or remove it |

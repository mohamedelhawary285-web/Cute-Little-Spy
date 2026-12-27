# Implementation Plan: Invitations, Sign-in and Members

**Branch**: `002-invitations-and-members` | **Date**: 2026-12-26 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-invitations-and-members/spec.md`

## Summary

Give people a way in: sign-in pages, invitations by email, and joining a tenant. Then give administrators the pages for members, regions, assignments, ownership and the audit log. Most rules and services exist from spec `001`. This plan fills in five invitation routes, adds five migrations and an email sender, and builds the pages.

## Technical Context

**Language/Version**: Python 3.15 target, 3.14 floor (API); TypeScript on Node 22 LTS (web); PostgreSQL through Supabase

**Primary Dependencies**: FastAPI, asyncpg, httpx; Next.js 16.5.1, next-intl, `@supabase/ssr` 0.12.7. **No new package**

**Storage**: Supabase Postgres with RLS. No new table

**Testing**: pgTAP, pytest, Vitest, Playwright (`e2e/` with the mock API; `e2e-prod/` with a real session)

**Target Platform**: Containers in Frankfurt; current desktop, tablet and phone browsers

**Project Type**: Web application in a monorepo (`apps/web`, `apps/api`, `supabase`)

**Performance Goals**: First page under 3 s after sign-in (SC-005); 95% of emails within 2 minutes (SC-002)

**Constraints**: Frozen API contract (additions only); forward-only migrations; files under 500 lines; no link secret in any log

**Scale/Scope**: 8 stories, 50 requirements, 5 migrations, 5 routes built, 1 added and 5 extended, 16 routes on the web

## Constitution Check

*Checked before research and again after design. Result: pass, no violations.*

| Principle | How this plan meets it |
|---|---|
| I. Tenant isolation | No new table. New functions check the caller's role in the database. The service role creates one account from one function, audited before and after |
| II. Spec-driven | Spec, clarification, plan and tasks exist. `/speckit-analyze` runs before code |
| III. Test first | Each story starts with failing tests. P1 journeys run in English and Arabic |
| IV. Bilingual | All texts in message files. Invitation and ownership emails use one language each; Supabase's stay bilingual (D42) |
| VI. Security | Every sign-in, email links included, goes through the API and is recorded (R3). Only the hash of a link secret is stored; the secret stays out of logs (R4). Roles are checked on the page, in the API and in the database |
| VII. Simplicity | No new service or package. Email is not queued, because the queue would store the secret (R8) |
| VIII. Observable | Every email has a visible status and "send again" |
| IX. Accountability | Claude Code writes the pgTAP suite, everything on sign-in and sessions, and secret handling. See "Who writes what" in `tasks.md` |
| X. Roles | The five roles are unchanged. A Field Supervisor reads only their own assignments |

V does not apply: no market data changes.

## Risks

| Risk | Answer |
|---|---|
| All visitors share one sign-in limit (R2) | Built first, in the foundation phase |
| Hosted projects keep the old email templates | A checked step in `quickstart.md`. The product owner or an approved command applies it |
| The free development project does not end sessions (R10) | Tested on the local stack. Production needs Pro before a customer signs in (A23) |
| The nightly job deletes or erases sign-in accounts (R14) | Five conditions, each with its own pgTAP case, tested before the job is scheduled |
| Real email needs A2 and A5 | Every test uses a stand-in. Only SC-002 waits |

## Project Structure

### Documentation (this feature)

```text
specs/002-invitations-and-members/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md
└── contracts/   http-api.md, sql-interface.md, ui-contract.md
```

### Source Code (repository root)

```text
supabase/
├── migrations/0068 … 0073
├── templates/{magic-link,recovery}.html
└── tests/565_*.sql, {570…573}_*.sql

apps/api/src/api/
├── mail.py, mail_texts.py
├── security/{client_address,invited_account,invite_throttle}.py
└── routers/{invitations,members,assignments,audit,auth}.py

packages/py-core/src/py_core/
├── domain/audit_actions.py
└── services/{invitation_service,membership_service}.py

apps/web/
├── app/[locale]/(account)/…        account pages
├── app/[locale]/enter/route.ts
├── app/[locale]/app/admin/…        administration pages
├── app/[locale]/app/my-area/
├── src/lib/account/…               sign-in, joining and tenant actions
├── src/lib/admin/…                 reads and actions of the administration pages
├── src/components/{account,admin}/…
├── e2e/                            with the mock API
└── e2e-prod/                       with a real session and a stand-in for email
```

**Structure Decision**: Keep the present layout. Public pages get the route group `(account)`, so they never load the app's navigation or data.

## Complexity Tracking

No violations to justify.

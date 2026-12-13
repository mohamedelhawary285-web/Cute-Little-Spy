# 001 — Foundation: Tenancy, Auth, Roles, App Shell

> **Partly superseded by plan v2.2.** The four-role model below (Owner, Admin, Analyst, Viewer) is
> replaced by the six-role model with region and store assignment scope — see ADR 0002 and
> `docs/architecture/roles-and-permissions.md`. The reference to Supabase
> `inviteUserByEmail` is replaced by the API-owned invitation workflow — see ADR 0006 and
> `docs/architecture/invitations.md`. The frontend pins in Plan notes were updated on 2026-12-11 to
**Next.js 16.5.x / React 19.3 / next-intl 4.17.x / Tailwind v4** (**D54**, ADR 0012; **D2
superseded**), and `middleware.ts` is now `proxy.ts`. Everything else in this brief stands.

## Specify input

Build the foundation of Cute Little Co Spy AI, a multi-tenant competitor-research SaaS.

A **tenant** is one customer company. Tenants are created only by the platform operator; there is
no public sign-up. When the operator creates a tenant, they invite its first **Owner** by email.
Owners and Admins can then invite teammates by email. People sign in with their own email address
using either email + password or a one-time magic link. Invitations expire after 7 days and can
be resent or revoked.

Roles inside a tenant:
- **Owner**: everything, including deleting the tenant's data and transferring ownership.
- **Admin**: manage members and invitations, manage all data.
- **Analyst**: upload data, review AI extractions, edit company profile and competitors, use the
  dashboard and exports.
- **Viewer**: read-only access to dashboards and data; can export.

A user's data must never be visible to users of another tenant, under any circumstances. A
suspended tenant's users cannot sign in and see a clear message.

The app is fully bilingual: English (left-to-right) and Arabic (right-to-left). Users pick their
language; the choice is remembered. The signed-in app shell has navigation for Dashboard,
Competitors, Our Company, Uploads, Review, Admin (by role), plus a language switch and profile
menu.

User stories (priority):
- P1: As an invited user, I accept an invitation, set a password, and land in my tenant's app.
- P1: As a user, I sign in with password or magic link and sign out.
- P1: As a user of tenant A, I can never see any data of tenant B.
- P1: As a user, I switch the interface between English and Arabic and the layout mirrors.
- P2: As an Owner/Admin, I invite a teammate with a role, resend or revoke an invite.
- P2: As a user, I reset a forgotten password.
- P3: As a user who belongs to more than one tenant, I switch the active tenant.

Success criteria: sign-in to dashboard in under 3 seconds on a normal connection; 100% of
tenant tables covered by isolation tests; every screen usable in Arabic with no mirrored-layout
defects.

## Plan notes

- Monorepo scaffold per constitution (`apps/web`, `apps/api`, `apps/worker`, `packages/py-core`,
  `supabase/`), pnpm workspaces, uv, GitHub Actions CI (lint, type-check, tests, migration
  dry-run), Dockerfiles per deployable, Bunny Magic Containers deploy to Frankfurt for `dev`.
- Supabase Auth: disable public sign-ups; invites via the Admin API from `api`; custom access
  token hook adds `tenant_ids` and active `tenant_id`/`role` claims.
- Tables: `tenants` (status active/suspended), `profiles`, `memberships` (tenant_id, user_id,
  role), `invitations`, `platform_admins`, `audit_log` (append-only).
- RLS helper functions `is_member(tenant_id)` and `has_role(tenant_id, roles[])`; pgTAP tests.
- **Next.js 16.5.x** (pinned exactly) App Router with **React 19.3**, **next-intl 4.17.x** with the
  `[locale]` segment (`en`, `ar`), `dir` on `<html>`, **Tailwind v4**, Arabic font (e.g. IBM Plex
  Sans Arabic) + Latin font from the design system (**D54**, **D55**, ADR
  `../decisions/0012-nextjs-16-active-lts.md`; **D2 superseded**). next-intl v3 does not support
  Next.js 16, which is why that pin moves with the framework rather than independently.
- Auth checks in server components and route handlers, **not just `proxy.ts`** — Next.js 16's rename
  of `middleware.ts`, which inherits the same constraint verbatim: it refreshes the session and
  routes locales, and it is **not** an authorization boundary (constitution VI).
- Supabase dev project: `ntkpnqbpazmmgakhvwwp` (eu-central-1).

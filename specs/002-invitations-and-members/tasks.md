# Tasks: Invitations, Sign-in and Members

**Input**: Design documents from `/specs/002-invitations-and-members/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: Required by Constitution III. Write each test task first and see it fail.

**Format**: `[ID] [P?] [Story?] Description`. `[P]` means different files and no dependency on an unfinished task. Migration tasks are never `[P]`: their numbers are ordered.

**Short names**: SQL = `contracts/sql-interface.md`, HTTP = `contracts/http-api.md`, UI = `contracts/ui-contract.md`, R*n* = a section of `research.md`. `WEB` = `apps/web/app/[locale]`.

## Who writes what

Constitution IX reserves these for Claude Code: the pgTAP suite, sign-in and session code, secret handling, CI, `docs/architecture/**`, `docs/decisions/**`, and every test of a role or tenant check.

A **role** is the agent file in `.opencode/agents/` whose job rules the writer reads first. The product owner chooses the model for each task. Each phase repeats its own roles.

| Role | Tasks |
|---|---|
| **Claude Code** | T001–T013, T015–T017, T019–T028, T031–T034, T036, T037, T043, T044, T046, T048–T066, T069, T080, T081, T083–T087, T092, T096, T101–T110 |
| `senior-database-engineer` | T041, T070 |
| `senior-api-engineer` | T029, T042, T071, T093 |
| `senior-backend-developer` | T045 |
| `senior-frontend-developer` | T030, T047, T072, T076–T078, T082, T088, T094, T095 |
| `senior-qa-automation-engineer` | T014, T018, T038–T040, T068, T074, T075, T090, T091, T097, T099 |
| `senior-ui-ux-designer` | Checks each design before the product owner sees it: T012, T035, T048, T067, T073, T079, T084, T089 |
| **Product owner** | Approves those eight designs and the hosted changes (T107), checks the Arabic (T098), runs the test with new people (T100) |
| `reviewer` | No tasks of its own. Extra read-only check of every migration: T005, T041, T052, T060, T070 |

- **Tests first.** Claude Code's database and role tests exist and fail before a role writes the code.
- **Mixed tests.** In T018, T038, T040, T068, T074 and T090, Claude Code writes the role checks first and the QA role adds the rest.
- **Only Claude Code edits `supabase/tests/**`.** A role that thinks a test is wrong reports it.
- One writer at a time in a worktree. Each delegated change passes `/sparc:reviewer`, then Claude Code's review.
- **Every page waits for its design approval task.** No commit or push without the product owner's request.
- A route task includes regenerating `contracts/openapi.foundation.json` and `packages/api-client`, `contracts/CHANGELOG.md`, and removing the route from `contracts/not_implemented.txt`.

---

## Phase 1: Setup

**Roles**: Claude Code T001–T003

- [X] T001 Run `/speckit-analyze` for this folder and fix every CRITICAL finding in `specs/002-invitations-and-members/`
- [X] T002 [P] Add the ownership-transfer decision (reverses part of D15 and D68) and the choices of R4, R10, R11 and R14 as new entries in `docs/open-items.md`
- [X] T003 [P] Add the settings of HTTP "Headers and settings" (names only, no values) to `docs/architecture/infrastructure.md`

---

## Phase 2: Foundation (blocks every story)

**Roles**: Claude Code T004–T011 · `reviewer` T005 (extra check)

- [X] T004 [P] Write failing tests in `apps/api/tests/unit/test_client_address.py`: right secret, wrong secret, no secret set, invalid address, two visitors behind one web server get separate limits. Also write failing pgTAP tests in `supabase/tests/565_origin_limits.sql`: the new scope, giving back an attempt for the two visitor limits only, never for an email address, never below zero, and who may call it
- [X] T005 Write `supabase/migrations/0068_origin_limits.sql` per SQL, with `SignInLimit.scope` as defined in `data-model.md`. Create `apps/api/src/api/security/client_address.py` (R2) and use it in `apps/api/src/api/routers/auth.py`, `apps/api/src/api/security/security_events.py` and `apps/api/src/api/main.py`
- [X] T006 [P] Write failing tests in `apps/web/src/lib/account/__tests__/visitor.test.ts` for reading only the header named by `CLIENT_ADDRESS_HEADER`
- [X] T007 Create `apps/web/src/lib/account/visitor.ts` and send both headers on every API call from `apps/web/src/lib/api/client.ts` and `apps/web/src/lib/records/server.ts`
- [X] T008 [P] Write failing tests in `apps/web/src/lib/account/__tests__/next-path.test.ts` for FR-010: other sites, `//host`, backslashes, encoded forms, the other locale
- [X] T009 Create `apps/web/src/lib/account/next-path.ts` and `apps/web/src/lib/account/session.ts` (server client that can write cookies; cookie names and options of R4 and R12)
- [X] T010 Create the route group layout `WEB/(account)/layout.tsx` with no app navigation or data, plus `no-store` and `Referrer-Policy: no-referrer` for account pages and `no-store` for `/app/**` in `apps/web/proxy.ts`
- [X] T011 Extend `scripts/prod_signin_e2e.mjs` with a loopback stand-in for Resend, the local mail inbox address and the new settings, and add an `ar` project to `apps/web/playwright.prod.config.ts`

**Checkpoint**: Two visitors no longer share a limit, a success does not use it up, and tests can read emails.

---

## Phase 3: User Story 1 - A person signs in and out (P1) 🎯 MVP

**Roles**: Claude Code T012, T013, T015–T017, T019–T028, T031–T034 · `senior-api-engineer` T029 · `senior-frontend-developer` T030 · `senior-qa-automation-engineer` T014, T018 · `senior-ui-ux-designer` T012 (design check) · product owner T012 (approval or check) · Claude Code writes the role checks in T018 first

**Goal**: Sign in by password or email link, reset a password, sign out. A Field Supervisor lands on "My area".

**Independent test**: With a seeded account, do all four in English and Arabic. With a seeded Field Supervisor, see their regions in "My area".

- [x] T012 [US1] Get the product owner's approval of the designs for the account pages and "My area" in UI, in English and Arabic, both themes, phone and desktop, and record it in `specs/002-invitations-and-members/checklists/design-approvals.md`

### Tests

- [X] T013 [P] [US1] Write failing tests in `apps/web/src/lib/account/__tests__/actions.test.ts`: same message for a wrong password and an unknown address, retry time shown, password rule refusals, other sessions ended after a reset, cookies cleared on sign-out
- [X] T014 [P] [US1] Write failing component tests in `apps/web/src/components/account/__tests__/forms.test.tsx`: labels, error announcement, password rule shown before submit, the "Show" button, both directions
- [X] T015 [P] [US1] Write failing tests in `apps/web/src/lib/account/__tests__/enter.test.ts` for each outcome of R12: none, one, remembered, several, suspended, Field Supervisor
- [X] T016 [P] [US1] Write failing journeys in `apps/web/e2e-prod/account.spec.ts` for story 1 scenarios 1 to 9, including a used link, Back after sign-out, an outside `next` address, and the `no-store` and `Referrer-Policy` headers of T010
- [X] T017 [P] [US1] Extend `apps/api/tests/integration/test_assignments.py` before T029: a Field Supervisor gets names for their own rows only, a Viewer is refused, another tenant's names never appear
- [X] T018 [P] [US1] Write failing journeys in `apps/web/e2e/my-area.spec.ts`: with a region, without one, refused for every other role, with routes in `apps/web/e2e/mock-regions.mjs`
- [X] T019 [P] [US1] Write failing tests in `apps/api/tests/test_auth_confirm.py`: both link types, used, old and unknown links answered alike, failures counted per visitor, a success not counted, the outcome recorded, nothing secret logged

### Implementation

- [X] T020 [US1] Set `[auth.sessions]` to the values of R10 in `supabase/config.toml`, and add a test of both limits with short values in `apps/api/tests/integration/test_session_limits.py`
- [X] T021 [US1] Change the links in `supabase/templates/magic-link.html` and `supabase/templates/recovery.html` (R3)
- [X] T022 [US1] Build `POST /auth/confirm` in `apps/api/src/api/routers/auth.py` (HTTP, R3) and add it to `contracts/stable.txt`
- [X] T023 [US1] Build sign-in, email link, forgotten password, confirm, reset and sign-out actions in `apps/web/src/lib/account/actions.ts` (R1, R3, R11), with links confirmed through `POST /auth/confirm`
- [X] T024 [US1] Build `WEB/(account)/sign-in/page.tsx` and `WEB/(account)/forgot-password/page.tsx` with their forms in `apps/web/src/components/account/`. First add the font, text sizes and corners of the approved design to `apps/web/design/tokens.json`, without changing the pages already built (`checklists/design-approvals.md`, T012)
- [X] T025 [US1] Build `WEB/(account)/auth/confirm/page.tsx` and `WEB/(account)/reset-password/page.tsx`
- [X] T026 [US1] Build `WEB/enter/route.ts` with its rules in `apps/web/src/lib/account/enter.ts` (R12)
- [X] T027 [US1] Build `WEB/(account)/choose-tenant/page.tsx`, `WEB/(account)/no-tenant/page.tsx` and `WEB/(account)/suspended/page.tsx`
- [X] T028 [US1] Replace the placeholder `WEB/page.tsx` with the redirect of FR-012, and update `apps/web/e2e/smoke.spec.ts`, which opens the placeholder
- [X] T029 [US1] Return the region names from `apps/api/src/api/routers/assignments.py` (R15)
- [X] T030 [US1] Build `WEB/app/my-area/page.tsx`, add it to `apps/web/src/components/shell/app-nav.tsx`, and send a Field Supervisor there from `WEB/app/(dashboard)/page.tsx`
- [X] T031 [US1] Send signed-out visitors of `WEB/app/layout.tsx` to sign-in with a safe `next`, visitors without a usable tenant to `/enter`, and reload a page restored by Back. Update the signed-out test in `apps/web/e2e-prod/signin.spec.ts` to expect the sign-in page
- [X] T032 [US1] Add "Sign out" to `apps/web/src/components/shell/app-nav.tsx`
- [X] T033 [US1] Apply the logo rules of spec `015` FR-075 on the sign-in page in `apps/web/src/components/account/sign-in-logo.tsx`. The eyes look away while the password field has the focus; test it in T016
- [X] T034 [US1] Make T013 to T020 pass, and check that `apps/api/tests/test_auth_routes.py` and `test_throttle.py` still do

**Checkpoint**: A seeded person can use the product without test tools.

---

## Phase 4: User Story 2 - An administrator invites a colleague (P1) 🎯 MVP

**Roles**: Claude Code T036, T037, T043, T044, T046 · `senior-database-engineer` T041 · `senior-api-engineer` T042 · `senior-backend-developer` T045 · `senior-frontend-developer` T047 · `senior-qa-automation-engineer` T038–T040 · `senior-ui-ux-designer` T035 (design check) · product owner T035 (approval or check) · `reviewer` T041 (extra check) · Claude Code writes the role checks in T038 and T040 first

**Goal**: Send, list, resend and revoke invitations.

**Independent test**: Invite, resend and revoke an address; only the newest link is ever valid.

- [x] T035 [US2] Get approval of the designs for the invitations page and dialog, and for both invitation emails (English, Arabic), and record it in `specs/002-invitations-and-members/checklists/design-approvals.md`

### Tests

- [X] T036 [P] [US2] Write failing pgTAP tests in `supabase/tests/570_invitation_workflow.sql` for every new field and rule in `data-model.md`, the trigger, the grants, the unique index with an expired row, resend order, old rows marked `failed`, `invitation_send_wait` per role, and tenant isolation
- [X] T037 [P] [US2] Write failing role, tenant and secret tests in `apps/api/tests/integration/test_invitations.py`: each role on each route, Admin and Owner invitations, another tenant's ids and regions, and no link secret in any response, log or audit entry, and no invited address in any audit entry (FR-047)
- [X] T038 [P] [US2] Add failing behaviour tests to `apps/api/tests/integration/test_invitations_workflow.py`: duplicates, member, status filter, resend and revoke from each status, 50 an hour with `Retry-After`, a failed and an interrupted email
- [X] T039 [P] [US2] Write failing tests in `apps/api/tests/unit/test_mail.py`: both languages, escaping, direction, fragment link, timeout, no key, nothing secret logged
- [X] T040 [P] [US2] Write failing journeys in `apps/web/e2e/invitations.spec.ts`, with routes added in `apps/web/e2e/mock-admin.mjs`

### Implementation

- [X] T041 [US2] Write `supabase/migrations/0069_invitation_workflow.sql` per SQL. It implements these fields as defined in `data-model.md`: `Invitation.email`, `Invitation.role`, `Invitation.token_hash`, `Invitation.pending_assignments`, `Invitation.expires_at`, `Invitation.superseded_by`, `Invitation.locale`, `Invitation.email_status`, `Invitation.email_status_at`, `Invitation.expired_at`, `Invitation.skipped_regions` and `Invitation.email_erased_at`
- [X] T042 [US2] Add the new audit actions to `packages/py-core/src/py_core/domain/audit_actions.py`, and the new problems with English and Arabic texts to `apps/api/src/api/problems.py` and `apps/api/src/api/problem_texts.py`
- [X] T043 [US2] Create `apps/api/src/api/mail.py` and `apps/api/src/api/mail_texts.py` (R8), and send after commit from `apps/api/src/api/main.py`
- [X] T044 [US2] Create `packages/py-core/src/py_core/services/invitation_service.py`: create, list, resend and revoke, with audit entries. Request values follow `data-model.md` `Invitation.email`, `Invitation.role`, `Invitation.pending_assignments` and `Invitation.locale`
- [X] T045 [US2] Build the four administrator routes in `apps/api/src/api/routers/invitations.py`, and update `apps/api/tests/integration/test_invitations_declared.py`
- [X] T046 [US2] Add the Administration group to `apps/web/src/components/shell/app-nav.tsx` and the role rules of UI to `apps/web/src/lib/admin/access.ts`, with tests in `apps/web/src/lib/admin/__tests__/access.test.ts`
- [X] T047 [US2] Build `WEB/app/admin/invitations/page.tsx` with `apps/web/src/lib/admin/invitations.ts` and `apps/web/src/components/admin/invitation-dialog.tsx`

**Checkpoint**: Invitations are sent and managed.

---

## Phase 5: User Story 3 - An invited person joins the tenant (P1) 🎯 MVP

**Roles**: Claude Code T048–T066 · `senior-ui-ux-designer` T048 (design check) · product owner T048 (approval or check) · `reviewer` T052, T060 (extra check)

**Goal**: Join with a new or an existing account.

**Independent test**: One new address and one with an account elsewhere each gain exactly one membership with the invited role.

- [X] T048 [US3] Get approval of the designs for every state of `/invite/accept` in UI and record it in `specs/002-invitations-and-members/checklists/design-approvals.md`

### Tests

- [X] T049 [P] [US3] Write failing pgTAP tests in `supabase/tests/571_accept_invitation.sql`: every refusal alike, name required only after validity, regions assigned, a deleted region skipped, a platform operator refused, erased accounts, and `invitation_next_step` and `record_invited_account` for each case, called signed out, before and after creation, writing only its two fixed entries
- [X] T050 [P] [US3] Write failing tests in `apps/api/tests/integration/test_invitation_accept.py` for every row of the HTTP table, identical refusal bodies, two simultaneous attempts, an account created once under two first calls, the attempt recorded even when creation fails, and the limit of 20, which a success does not use up
- [X] T051 [P] [US3] Write failing journeys in `apps/web/e2e-prod/join.spec.ts`: new person, existing person, wrong account, resent link, opened but not accepted, password email opened in another browser

### Implementation

- [X] T052 [US3] Write `supabase/migrations/0071_accept_invitation.sql` per SQL, saving `Person.full_name` and `Invitation.skipped_regions` as defined in `data-model.md`
- [X] T053 [US3] Create `apps/api/src/api/security/invited_account.py` (R5) and `apps/api/src/api/security/invite_throttle.py` (R9)
- [X] T054 [US3] Update the callers of the one-argument function in `supabase/tests/100_invitations.sql`, `supabase/tests/130_platform_admin_exclusivity.sql`, `supabase/tests/145_erasure_reach.sql`, `apps/api/tests/integration/test_concurrent_guards.py` and `apps/api/tests/test_audit_coverage.py` (a name is now required) without weakening an assertion
- [X] T055 [US3] Build `POST /invitations/accept` in `apps/api/src/api/routers/invitations.py`. The body follows `data-model.md` `Person.full_name`
- [X] T056 [US3] Build the joining actions in `apps/web/src/lib/account/invite.ts` (cookie of R4, name, accept, then `/enter` for the joined tenant)
- [X] T057 [US3] Build `WEB/(account)/invite/accept/page.tsx` and `apps/web/src/components/account/invite-steps.tsx` with every state in UI
- [X] T058 [US3] Return a person to the invitation after sign-in and after choosing a password, in `apps/web/src/lib/account/actions.ts`

### Erasing old addresses

- [X] T059 [US3] Write failing pgTAP tests in `supabase/tests/572_invitation_housekeeping.sql`: day 89 and day 91, each status, the five account conditions one by one, an unused account without history deleted, one that signed in once erased instead, a second run changes nothing
- [X] T060 [US3] Write `supabase/migrations/0072_invitation_housekeeping.sql` per SQL and R14, setting `Invitation.expired_at` and `Invitation.email_erased_at` as defined in `data-model.md`
- [X] T061 [US3] Correct `docs/architecture/invitations.md`: fragment link, no address in audit entries, regions and name on acceptance, erasure

### Saving into the right tenant

A person can belong to two tenants from here on, so this ships with the MVP.

- [X] T062 [US3] Write failing tests in `apps/web/src/lib/account/__tests__/form-tenant.test.ts`: a form from another tenant, a missing tenant and a changed cookie are all refused, and nothing is saved
- [X] T063 [US3] Build `apiForForm()` in `apps/web/src/lib/account/form-tenant.ts` (R12)
- [X] T064 [US3] Use `apiForForm()` in every existing save: `apps/web/src/lib/records/actions.ts`, `apps/web/app/api/pictures/route.ts`, their forms in `apps/web/src/components/records/`, and `apps/web/src/lib/admin/*.ts`
- [X] T065 [US3] Add a test in `apps/web/src/lib/account/__tests__/every-form.test.ts` that fails when a Server Action saves without `apiForForm()`

### Close the MVP

- [X] T066 [US3] Make T049 to T051, T059 and T062 pass, with `apps/web/e2e-prod/join.spec.ts` run through `pnpm e2e:prod`

**Checkpoint: MVP.** A colleague can be invited, join and work. Stop here and check it with the product owner.

---

## Phase 6: User Story 4 - An administrator manages members (P2)

**Roles**: Claude Code T069 · `senior-database-engineer` T070 · `senior-api-engineer` T071 · `senior-frontend-developer` T072 · `senior-qa-automation-engineer` T068 · `senior-ui-ux-designer` T067 (design check) · product owner T067 (approval or check) · `reviewer` T070 (extra check) · Claude Code writes the role checks in T068 first

**Goal**: See members, change a role, remove a member.

**Independent test**: Change one member and remove another while both are signed in; both changes apply on their next action.

- [X] T067 [US4] Get approval of the designs for the members page and its confirmations and record it in `specs/002-invitations-and-members/checklists/design-approvals.md`
- [X] T068 [P] [US4] Write failing journeys in `apps/web/e2e/members.spec.ts`, including the last Owner (SC-010) and a changed role and a removal that apply on the next action (SC-008), with routes in `apps/web/e2e/mock-admin.mjs`
- [X] T069 [P] [US4] Write failing tests in `supabase/tests/573_member_directory.sql` and add to `apps/api/tests/integration/test_members.py`: addresses for the three reading roles only, never another tenant's; `audit_actor_names` for each role, former members, erased people and another tenant's ids; and rejoining without old assignments
- [X] T070 [US4] Write `supabase/migrations/0073_member_directory.sql` per SQL
- [X] T071 [US4] Return `email` from `packages/py-core/src/py_core/services/membership_service.py` and `apps/api/src/api/routers/members.py`
- [X] T072 [US4] Build `WEB/app/admin/members/page.tsx`, `apps/web/src/lib/admin/members.ts` and `apps/web/src/components/admin/member-actions.tsx`, with the confirmations of UI and the current state shown after a conflict

**Checkpoint**: Access can be corrected and ended.

---

## Phase 7: User Story 5 - An administrator sets where a supervisor works (P2)

**Roles**: `senior-frontend-developer` T076–T078 · `senior-qa-automation-engineer` T074, T075 · `senior-ui-ux-designer` T073 (design check) · product owner T073 (approval or check) · Claude Code writes the role checks in T074 first

**Goal**: Build the region tree and assign supervisors. "My area" exists since story 1.

**Independent test**: Assign the middle of a three-level tree and see it in "My area"; withdraw it and see the empty message.

- [X] T073 [US5] Get approval of the designs for regions and assignments and record it in `specs/002-invitations-and-members/checklists/design-approvals.md`
- [x] T074 [P] [US5] Write failing journeys in `apps/web/e2e/regions-assignments.spec.ts`, including an assignment that appears in and leaves "My area", with routes in `apps/web/e2e/mock-regions.mjs`
- [x] T075 [P] [US5] Write failing tests in `apps/web/src/lib/admin/__tests__/region-tree.test.ts`: order, eight levels, a missing parent, pages of results joined
- [x] T076 [US5] Build `apps/web/src/lib/admin/region-tree.ts`, `apps/web/src/lib/admin/regions.ts`, `apps/web/src/components/admin/region-tree.tsx` and `WEB/app/admin/regions/page.tsx`
- [x] T077 [US5] Build `WEB/app/admin/assignments/page.tsx` and `apps/web/src/lib/admin/assignments.ts`: current and withdrawn, supervisors without a region, every supervisor of each region (D77), submit choice, no store choice
- [x] T078 [US5] Add planned regions to `apps/web/src/components/admin/invitation-dialog.tsx`, for Field Supervisors only (FR-018), show skipped regions in the list, and say so after "Send again" when a planned region was dropped because it no longer exists

**Checkpoint**: Administrators decide where supervisors work.

---

## Phase 8: User Story 6 - A person changes between tenants (P2)

**Roles**: Claude Code T080, T081, T083 · `senior-frontend-developer` T082 · `senior-ui-ux-designer` T079 (design check) · product owner T079 (approval or check)

**Goal**: See the current tenant and switch.

**Independent test**: Switch between two tenants with different roles; data and controls change completely.

- [X] T079 [US6] Get approval of the design for the tenant name and switch and record it in `specs/002-invitations-and-members/checklists/design-approvals.md`
- [X] T080 [P] [US6] Write failing tests in `apps/web/src/lib/account/__tests__/tenant.test.ts`: a tenant the person left, a suspended one and a changed cookie
- [X] T081 [P] [US6] Write failing journeys in `apps/web/e2e-prod/switch.spec.ts`, including two tabs and signing in again
- [X] T082 [US6] Build `apps/web/src/components/shell/tenant-switch.tsx` and place it in `apps/web/src/components/shell/app-nav.tsx`
- [X] T083 [US6] Build the switch action in `apps/web/src/lib/account/tenant.ts` (R12)

**Checkpoint**: A person can move between their tenants.

---

## Phase 9: User Story 7 - An Owner hands over ownership (P3)

**Roles**: Claude Code T084–T087 · `senior-frontend-developer` T088 · `senior-ui-ux-designer` T084 (design check) · product owner T084 (approval or check)

**Goal**: Transfer ownership and tell both people.

**Independent test**: Transfer it; an Owner exists throughout, both roles apply at once, both people get an email.

- [x] T084 [US7] Get approval of the designs for the transfer dialog and both emails and record it in `specs/002-invitations-and-members/checklists/design-approvals.md`
- [x] T085 [P] [US7] Extend `apps/api/tests/integration/test_ownership.py` with failing tests: two emails in each person's language, none after a refused transfer, none for a role change or removal, and a failed email leaves the transfer in place
- [x] T086 [P] [US7] Write failing journeys in `apps/web/e2e/ownership.spec.ts`: offered to Owners only, names the new Owner, says who can undo it
- [x] T087 [US7] Send the emails from `apps/api/src/api/routers/members.py` with texts in `apps/api/src/api/mail_texts.py`
- [x] T088 [US7] Build `apps/web/src/components/admin/transfer-dialog.tsx` and its action in `apps/web/src/lib/admin/member-actions.ts`

---

## Phase 10: User Story 8 - An administrator reads the audit log (P3)

**Roles**: Claude Code T092 · `senior-api-engineer` T093 · `senior-frontend-developer` T094, T095 · `senior-qa-automation-engineer` T090, T091 · `senior-ui-ux-designer` T089 (design check) · product owner T089 (approval or check) · Claude Code writes the role checks in T090 first

**Goal**: Read, filter and download the log.

**Independent test**: Invite, change and remove a member, then find each entry by filter and in the file.

- [x] T089 [US8] Get approval of the design for the audit page and record it in `specs/002-invitations-and-members/checklists/design-approvals.md`
- [x] T090 [P] [US8] Write failing journeys in `apps/web/e2e/audit.spec.ts`, with routes in `apps/web/e2e/mock-admin.mjs`
- [x] T091 [P] [US8] Write failing tests in `apps/web/src/lib/admin/__tests__/audit-text.test.ts`: every action in the registry has English and Arabic words, an unknown one still shows, times use the tenant's timezone
- [x] T092 [US8] Extend `apps/api/tests/integration/test_audit_log.py` and `test_audit_log_names.py` before T093: former members named, two erased people kept apart, no names from another tenant, a name that starts with `=`
- [x] T093 [US8] Return `actor_name` and `actor_erased` from `apps/api/src/api/routers/audit.py`, with the CSV columns last and values safe to open in a spreadsheet
- [x] T094 [US8] Build `apps/web/src/lib/admin/audit-text.ts`, `apps/web/src/lib/admin/audit.ts` and `WEB/app/admin/audit/page.tsx`
- [x] T095 [US8] Build the download in `WEB/app/admin/audit/download/route.ts`: same filter, all its pages, role checked again

---

## Phase 11: Finish

**Roles**: Claude Code T096, T101–T110 · `senior-qa-automation-engineer` T097, T099 · product owner T098, T100, T107 (approval or check)

- [X] T096 [P] Add every new page and route to the role matrix in `apps/api/tests/test_role_matrix.py` and `apps/web/e2e-prod/roles.spec.ts` (SC-009)
- [X] T097 [P] Add accessibility checks for every new page, both themes and directions, in `apps/web/e2e/admin-a11y.spec.ts` and `apps/web/e2e-prod/account-a11y.spec.ts` (SC-011)
- [ ] T098 [P] Check the Arabic texts in `apps/web/messages/ar.json` and `apps/api/src/api/mail_texts.py` with the product owner
- [X] T099 [P] Measure sign-in to first page on the production build in `apps/web/e2e-prod/signin.spec.ts` (SC-005)
- [ ] T100 [P] Hold the test with five new people and record it in `specs/002-invitations-and-members/checklists/usability.md` (SC-001, SC-003, SC-004)
- [X] T101 [P] Search captured API logs, responses and audit rows for link secrets across the whole suite in `apps/api/tests/integration/test_no_invitation_secret.py` (SC-007)
- [X] T102 Add a CI job for `pnpm e2e:prod` in `.github/workflows/ci.yml`
- [X] T103 [P] Update `docs/architecture/frontend.md` (routes, who reads them) and `docs/architecture/security.md` (90 days, visitor address)
- [X] T104 [P] Update spec `003`'s share of the work in `docs/implementation-plan.md`, and rows 1, 2, 4, 25 and 27 of `docs/traceability.md`
- [X] T105 Run a security review of the whole change and record it in `specs/002-invitations-and-members/checklists/security.md`
- [X] T106 Run every check in `quickstart.md`, by hand and automatic, and record the results in `specs/002-invitations-and-members/checklists/validation.md`
- [ ] T107 With the product owner's approval, apply the hosted steps of `quickstart.md` and record them in `docs/architecture/infrastructure.md` (needs A2, A5; session limits need A23)
- [ ] T108 Time ten real invitations after T107 and record them in `specs/002-invitations-and-members/checklists/validation.md` (SC-002)
- [X] T109 Run `/speckit-converge` and finish what it adds to `specs/002-invitations-and-members/tasks.md`
- [X] T110 Update the test counts and new settings in `CLAUDE.md`

---

## Dependencies

- **Setup → Foundation → everything else.** T005 comes before any sign-in page.
- **US1** needs only the foundation. **US2** needs US1's navigation and session; its API part can start with the foundation done.
- **US3** needs US2 (T041 to T045).
- **US4** needs T046. **US5** needs T046 and T047. **US6** needs US1 and T063. **US7** needs US4 and T043. **US8** needs T070.
- Migrations land in the order T005, T041, T052, T060, T070.

```text
Setup → Foundation → US1 → US2 → US3 (MVP) → US4 → US7
                                          │     └→ US8
                                          ├→ US5
                                          └→ US6
```

## Working in parallel

Only in separate worktrees, with one writer each.

- **US1**: T013, T014, T015, T016, T017, T018, T019
- **US2**: T036, T037, T038, T039, T040
- **US3**: T049, T050, T051
- **US4**: T068, T069 · **US5**: T074, T075 · **US6**: T080, T081 · **US7**: T085, T086 · **US8**: T090, T091
- After the MVP, US5 and US6 can run beside US4. `app-nav.tsx`, `mock-admin.mjs` and the message files are shared, so one person merges them.

## Order of delivery

1. **MVP**: T001 to T066. It includes "My area" and the protection of every form. Real invitations also need T107.
2. **Second release**: US4, US5 and US6.
3. **Third release**: US7 and US8, then Phase 11.

## Phase 12: Convergence

- [X] T111 CRITICAL: Record every download of the audit log in the audit log, in `apps/api/src/api/routers/audit.py`, with its words on the page per Constitution VI (missing)

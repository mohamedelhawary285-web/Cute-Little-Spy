# 002 — Market Data Model and Provenance

## Specify input

Define the market data that Cute Little Co Spy AI stores for each company a tenant tracks. A
"company" is either the tenant's **own company** or a **competitor**. Both use the same data
dimensions so they can be compared directly.

Data dimensions:
1. **Product catalogue**: products/services with name (EN/AR), category, description, SKU, status.
2. **Product features**: features per product, with value (yes/no, number, text) for comparison.
3. **Pricing**: price per product, currency, channel (online, in-store, wholesale), region, date
   observed; promotions flagged.
4. **Market share**: percentage per market segment, region and period.
5. **Revenue**: amount, currency, period, source (reported, estimated).
6. **Reviews**: source (e.g. Google, app store), rating, text, language, date.
7. **Marketing messaging**: channel, message text, theme/tagline, date seen.
8. **Headcount**: number of employees, date, source.
9. **Store and branch locations**: name, address, city, country, GPS coordinates, opening date,
   status (open/closed).
10. **Store images**: photos linked to a location, with date and optional GPS from the photo.

Every record must show where it came from: which uploaded file (and page or row), whether it was
typed manually, mapped from a spreadsheet, or extracted by AI, the AI's confidence, who approved
it and when. Users can see the history of changes to a record. Money is stored in its original
currency and also shown in the tenant's base currency using rates the tenant maintains.

User stories:
- P1: As an Analyst, every number on the dashboard can be traced to its source file.
- P1: As an Analyst, I can add, edit and delete records for any dimension manually.
- P2: As an Admin, I set the tenant's base currency and maintain exchange rates.
- P3: As an Analyst, I see the change history of a record.

## Plan notes

- Tables: `companies` (kind own|competitor), `products`, `features`, `prices`,
  `market_share`, `revenue`, `reviews`, `messaging`, `headcount`, `locations`
  (`geography(Point,4326)` via PostGIS), `store_images`, `fx_rates`, `record_history`.
- Shared provenance columns: `source_upload_id`, `source_locator` (page/row/cell),
  `method`, `confidence`, `status` (pending_review|approved|rejected), `approved_by`, `approved_at`.
- All tables carry `tenant_id` + RLS + pgTAP tests. Indexes on (`tenant_id`, `company_id`).
- Pydantic models in `packages/py-core` are the single source; generate TS types for `web`.

## Carried E2E journeys (from spec 001 quickstart §3.4)

The EN/AR Playwright journeys spec `001` deferred because it ships no screen. Each is a brief, not
code: one journey, run twice. Every `ar` run asserts the Arabic labels from
`apps/web/messages/ar.json` by message key, never the English text, and checks `dir="rtl"`.

### US3 - Accounts exist only by invitation (the invitation lifecycle)

The sign-in and tenant-switching half of US3 is carried in brief 003.

**Precondition:** a seeded tenant with an Owner and a Company Admin; a colleague's email with no
account; Resend configured so the invitation mail can be captured.

**Steps:**
1. Sign in as the Owner and open the members screen.
2. Invite the colleague by email as an Analyst. The invitation is listed as pending, with its
   expiry.
3. Invite the same email again. The second invitation is refused - one live invitation per email
   and tenant.
4. Open the invitation link as the colleague. The first call creates the account and asks for a
   password; set one that meets the published policy.
5. Sign in with the new account and accept the same invitation. The second call creates the
   membership.
6. Open the invitation link a third time.

**Expected outcome:** exactly one account and one membership exist, at the invited role; the third
attempt is refused with the same generic error as an expired, revoked or wrong-address token; no
self-service route creates an account (the UI side of `test_no_self_registration` and
`100_invitations`).

**EN/AR:** runs twice, `en` (LTR) and `ar` (RTL); the `ar` run asserts `ar.json[key]` for each
label and `dir="rtl"`, and the invitation email is checked in the recipient's language (D42).

### US5 - A Field Supervisor sees only their assigned area

**Precondition:** a tenant with the seeded eight-level region tree; an Admin; a Field Supervisor
with no assignment; data in a region outside the branch to be assigned.

**Steps:**
1. As the Admin, assign the Field Supervisor to a region partway down the tree.
2. As the supervisor, list everything you can reach.
3. As the Admin, try to assign scope at an individual store.
4. As the Admin, withdraw the region assignment.
5. As the supervisor, repeat step 2's branch-scoped listing in the same session.
6. As the Admin, assign again, then change the supervisor's role to Viewer.
7. Return them to Field Supervisor.
8. As the Admin, set a region's parent to one of its own descendants; then create a ninth level.

**Expected outcome:** step 2 lists the assigned region and everything beneath it, and nothing
outside; step 3 is refused with the specific documented reason (store-level scope arrives with the
store information in a later phase), not a generic failure; step 5 no longer returns the withdrawn
branch's data -- the contract's answer for a Field Supervisor outside their assigned scope is
`out_of_scope` 403 (spec 001 http-api §4), never a silent widening -- and the withdrawn assignment
stays on record; step 6 withdraws every assignment with one audit row each; step 7 restores
nothing; step 8 is refused for the cycle and then for the depth.

**EN/AR:** runs twice, `en` (LTR) and `ar` (RTL); the `ar` run asserts `ar.json[key]` for each label
and `dir="rtl"`, including the refusal reasons, which come from the translation files and not from
English server text.

### US6 - A tenant never loses its last Owner

**Precondition:** a tenant with exactly one Owner, a second member, and a Company Admin.

**Steps:**
1. As the sole Owner, try to remove yourself.
2. Try to change your own role to Analyst.
3. Promote the second member to Owner, then remove one of the two Owners.
4. Transfer ownership to an Admin member.
5. As the Company Admin, try to remove an Owner, then to change their role.
6. With two confirmed Owners again, open one Owner session for each; in each session remove the
   signed-in Owner, both at the same moment.

**Expected outcome:** 1 and 2 are refused with the last-Owner reason; 3 succeeds and one Owner
remains; 4 succeeds with an Owner present at every instant (promote before demote); 5 is refused
for both actions - Admins administer everyone except Owners; 6 leaves exactly one success and one
last-Owner refusal, with exactly one Owner remaining (the concurrent pair never removes both).

**EN/AR:** runs twice, `en` (LTR) and `ar` (RTL); the `ar` run asserts `ar.json[key]` for each label
and `dir="rtl"`, and the last-Owner refusal is checked in Arabic, not as an English string.

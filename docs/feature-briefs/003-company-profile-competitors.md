# 003 — Company Profile and Competitor Registry

## Specify input

Give each tenant a dedicated **Our Company** profile and a **Competitors** registry.

Our Company profile is a structured form (not an upload) with: company name (EN/AR), logo,
industry, markets/countries served, target segments, positioning statement, and sections for the
same data dimensions used for competitors — product catalogue and features, pricing, market
share, revenue, marketing messaging, headcount, and branch locations (picked on a map or entered as
coordinates). It can be saved partially and shows a completeness indicator.

The Competitors registry lists all competitors with name, logo, website, country, tags, number of
data records and last update. Users can create, edit, archive and restore competitors, and open a
competitor detail page showing all its data by dimension, its uploads, and its branches on a map.

User stories:
- P1: As an Analyst, I fill in and update our company profile, including branches on a map.
- P1: As an Analyst, I add a competitor and see all of its data on one page.
- P2: As an Analyst, I archive a competitor so it disappears from analysis but keeps its data.
- P2: As a Viewer, I browse competitors and our profile without editing.

## Plan notes

- Reuses 002 tables; `companies.kind = 'own'` is unique per tenant.
- Logos in Storage under `{tenant_id}/logos/`.
- MapLibre GL with a free tile source; RTL-aware controls.
- Completeness = filled dimensions / total dimensions.

## Carried E2E journeys (from spec 001 quickstart §3.4)

The EN/AR Playwright journeys spec `001` deferred because it ships no screen. Each is a brief, not
code: one journey, run twice. Every `ar` run asserts the Arabic labels from
`apps/web/messages/ar.json` by message key, never the English text, and checks `dir="rtl"`.

### US1 - A tenant's data is invisible to every other tenant

**Precondition:** two tenants, A and B, each seeded with similarly shaped companies, products and
prices; a person who is a member of A only; a second person who is a member of both.

**Steps:**
1. As the A-only member, open every list. Note an identifier belonging to B (from the seed).
2. Request B's record by its exact identifier in the URL.
3. Request an identifier that was never issued.
4. Compare status, body, message and, as far as the interface shows, timing.
5. As the dual member, act in A, then switch to B and reopen the same lists.
6. Attempt to move a record to another tenant through any edit the interface exposes.

**Expected outcome:** 1 shows A's rows only; 2 and 3 are indistinguishable - no error text,
status or timing reveals that B's record exists; 5's lists change completely with the switch; 6 is
refused. The operator-side security events record the refusals, and none of them appears in B's
audit log.

**EN/AR:** runs twice, `en` (LTR) and `ar` (RTL); the `ar` run asserts `ar.json[key]` for each
label and `dir="rtl"`, and the not-found message is compared in Arabic for both the existing and
the never-issued identifier.

### US2 - Access reflects today's permissions, not yesterday's

**Precondition:** a person signed in as an Analyst in tenant A; an Admin acting in another
session; a suspended tenant C with at least one member.

**Steps:**
1. While the Analyst is editing, the Admin changes their role to Viewer.
2. The Analyst saves.
3. The Admin removes the Analyst's membership; the Analyst acts again.
4. Sign in as C's member and open any business screen.
5. Take an action with no tenant selected.

**Expected outcome:** 2 is refused on the very next action, with no sign-out; 3 is refused as
"not a member of this tenant"; 4 signs in successfully but every business screen reports the
tenant suspended - a different outcome from not-a-member - and the tenant is still listed with its
suspended status; 5 is refused, never defaulted to the person's only membership or last choice.

**EN/AR:** runs twice, `en` (LTR) and `ar` (RTL); the `ar` run asserts `ar.json[key]` for each
label and `dir="rtl"`, and the suspended message is asserted in Arabic as distinct from the
not-a-member one.

### US3 - Accounts exist only by invitation (sign-in and tenant switching)

The invitation lifecycle is carried in brief 002.

**Precondition:** an existing account created by invitation that holds **two active
memberships**, in two tenants whose seeded records are distinguishable (step 4 switches tenants
and the visible data must change completely); a wrong password; a magic-link request; a redirect
target that is not on the published allow-list.

**Steps:**
1. Sign in with a wrong password. Repeat with an address that has no account.
2. Compare the two messages.
3. Request a single-use sign-in link, let it pass its published lifetime, then open it.
4. Sign in successfully, then switch tenants with the tenant switcher.
5. Sign out.
6. Attempt a sign-in that redirects to an unlisted destination.
7. In a fresh throttle window (no earlier attempt against either address), make eleven
   wrong-password attempts for one existing address, then eleven against an unknown address that
   has also had none.

**Expected outcome:** 2 is one identical message for both; 3 no longer signs anyone in; 4 changes
the visible data completely; 6 is refused; 7's eleventh attempt is refused with the retry delay,
and the refusal reveals nothing about whether either address exists.

**EN/AR:** runs twice, `en` (LTR) and `ar` (RTL); the `ar` run asserts `ar.json[key]` for each
label and `dir="rtl"`, including the identical sign-in error, which must be the same Arabic string
for both addresses.

### US4 - Six roles, each with enumerated permissions

**Precondition:** a tenant with one person per membership role (Owner, Admin, Analyst, Field
Supervisor, Viewer); a Platform Super Admin; a person who is Owner in A and Viewer in B.

**Steps:**
1. For each of the five membership roles, sign in and attempt every action in the permission
   matrix.
2. As the dual-role person, act in A and then in B.
3. As the Platform Super Admin, try to read a tenant's business data.
4. Try to record the Platform Super Admin as a tenant member.

**Expected outcome:** every cell matches the matrix, with no role silently gaining a permission
from sitting "above" another; the dual-role person holds exactly each tenant's role and nothing
more; 3 is refused - the platform admin's powers are the tenant lifecycle, accounts, usage and
configuration, not customer data; 4 is refused.

**EN/AR:** runs twice, `en` (LTR) and `ar` (RTL); the `ar` run asserts `ar.json[key]` for each
label and `dir="rtl"`, and the role names are read from the translation files rather than the
English enum values.

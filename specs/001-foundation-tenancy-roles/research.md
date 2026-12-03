# Phase 0 Research — Foundation: Tenancy, Roles, Regions and Assignment Scope

**Feature**: `001-foundation-tenancy-roles` · **Date**: 2026-12-03 · **Plan**: [plan.md](./plan.md)

Most of this feature's technology was settled before the specification existed: the stack is fixed
by constitution 1.4.0 §Technology Constraints, and the schema, policies, helpers and contract are
the design of record (**D35**) in `docs/design/p0-*.md`. Nothing in the Technical Context is
therefore marked NEEDS CLARIFICATION.

What research had to resolve is narrower and more interesting: the specification, after
`/speckit-clarify`, asks for **four things the design of record does not cover** — an operator-side
log of refused probes, a quantified failed-sign-in limit, personal-data erasure that leaves an
append-only audit trail intact, and withdrawal of region scope when a Field Supervisor is re-roled.
Two of the four turned out to be constrained by the Supabase plan the project is on, which is the
part of this document most likely to change someone's mind.

**Eight decisions (RD-01 … RD-08) and two external constraints (EC-01, EC-02).**

---

## EC-01 · The hook that could enforce the sign-in limit is Teams/Enterprise only

Supabase's **Password Verification Attempt** hook is the one mechanism inside Supabase Auth that
sees a failed password attempt and can refuse the next one. Its documentation lists it, with the MFA
Verification Attempt hook, as available on **Teams and Enterprise** plans; Free and Pro get only
Before User Created, Custom Access Token, Send SMS and Send Email.

The project runs Free for dev and prod and Pro for staging (`implementation-plan.md` §8), so the
hook is unavailable in every environment. Two further properties make it the wrong tool even if the
plan allowed it: its input is a `user_id` to be correlated to `auth.users`, so it cannot see an
attempt against an address with no account at all — exactly the case FR-021c is about — and the
documentation notes it "runs on unauthenticated requests", so it is itself abusable.

Supabase's own configurable limits, checked against the rate-limits documentation, are keyed on IP
address (sign-ups/sign-ins 30 per 5 min; `/auth/v1/token` 150 per 5 min covering password, refresh,
ID-token and PKCE grants; verification 30 per 5 min) or on a 60-second per-user cooldown for OTP,
signup confirmation and password reset. **None of them is "10 failures per email address per
hour", and none applies a graduated delay.** FR-021 cannot be met by configuration.

→ forces **RD-01**.

## EC-02 · Breach-password checking requires the Pro plan

FR-017 requires a password to be refused if it appears in known breach data. Supabase implements
exactly that — a HaveIBeenPwned k-anonymity check, sending only the first five characters of the
SHA-1 hash — as **leaked-password protection**, and its documentation puts the feature on the **Pro
plan and above**. On Free the toggle is unavailable.

The current allocation puts dev and prod on the two Free slots and staging on Pro. **Production on
Free therefore cannot satisfy FR-017**, and the same project needs Pro before the pilot anyway for
daily backups (action **A3**). This is a plan-allocation error, not a specification problem.

**Resolution — APPROVED by the product owner on 2026-12-03** (action **A23**, conflict **C12**, both
recorded in `docs/open-items.md`): production moves to **Pro** before the customer pilot or before it
holds any real customer credential or data, whichever comes first, with leaked-password protection
enabled and a breached password verified as refused on all three password-setting paths — invitation
first sign-in, password reset, password change. Development stays on Free, where the 10-character
minimum is the whole of the enforced policy and is what Gate 0 evidences; staging's plan is governed
by **A3** and is unchanged. **The upgrade is a blocking Gate 3 / R1 exit criterion and a hard
precondition of the customer pilot** (`roadmap.md` §3 and §5), so the pilot cannot start while
production is on Free, and FR-017 is not recorded as satisfied until all three verifications pass.

Building the HaveIBeenPwned range check into the API was considered — RD-01 already routes
authentication through the API, which would have made it possible — and was **rejected by the
product owner**: it duplicates a platform control and extends the product's own code into the
password-setting path. Spec `001` FR-017 now forbids it.

---

## RD-01 · Where the failed sign-in limits are enforced

**Decision**: **authentication requests are proxied through the API.** Three operations join the
foundation surface, all `stable` at Gate 0:

| Operation | Does |
|---|---|
| `POST /auth/sign-in` | Checks both counters, then performs the password grant against Supabase Auth server-side with the publishable key, returns the session for the browser to install with `supabase.auth.setSession()` |
| `POST /auth/magic-link` | Same counters, then requests the single-use link |
| `POST /auth/password-reset` | Same counters, then requests the reset mail |

The browser keeps Supabase JS for session refresh, `getSession` and sign-out, and **must never call
`signInWithPassword`** — enforced by an ESLint `no-restricted-properties` rule in `web-lint`, not by
review.

The counters live in one Postgres table, `auth_throttle`, keyed by a SHA-256 of the lowercased
address or of the request origin, never by the address itself. 10 failures per address per hour
(FR-021); **per origin, 100 failed attempts and 20 distinct addresses attempted per hour, counted
separately from each other and from the per-address limit** (FR-021b, FR-021d, clarified
2026-12-03 — the distinct-address count is what detects a sweep, and it fires at the twenty-first
address rather than the hundredth attempt, which is why a shared office connection is never the
collateral); an escalating delay of
1-2-4-8 seconds after the fifth failure, awaited by the API after its transaction has closed so it
never holds a database connection (FR-021); windows expire on their own and `pg_cron` prunes the
table, so no administrator can be involved in lifting a refusal (FR-021a); and every refusal returns
the same `rate_limited` problem body whether or not the address exists (FR-021c).

**Rationale**: EC-01 leaves no in-Supabase route to the requirement, and the requirement is approved
specification text. The API is the only place that sees every attempt, including attempts against
addresses that have no account.

**Alternatives considered**
- *Password Verification Attempt hook* — wrong plan tier (EC-01), and blind to unknown addresses, so
  FR-021c would rest on GoTrue's error wording rather than on anything this project controls.
- *Upgrade to Teams* — a large recurring cost to obtain one hook, when the same requirement fits in
  one table and one dependency.
- *Accept Supabase's defaults and amend the spec* — would mean weakening an approved requirement to
  fit a platform limitation, and a per-IP bucket is not a defence against one password tried across
  a thousand addresses, which is the attack FR-021b names.
- *Redis or an edge rate limiter* — forbidden by Principle VII without a decision record, and
  infrastructure for a counter that is two integers and a timestamp.

**Consequences**
- Proposed decision **D48**; `p0-auth-and-contract.md` §2, §4 and §6 need amending.
- A password crosses the API in transit. Mitigations: HTTPS only; the body is never logged, never
  stored and never echoed; the sign-in route is excluded from request-body logging explicitly rather
  than by omission; and the API holds no password at rest.
- Supabase's per-IP cap on `/auth/v1/token` will see the API's address for proxied password grants,
  so it degenerates into a product-wide cap and must be raised (`rate_limit_token_refresh`) and
  sized for peak sign-in volume. Refresh is unaffected — it stays in the browser. Enabling
  `Sb-Forwarded-For` would restore per-client keying but requires a secret API key on that call,
  which touches the service-role confinement rule, so it is recorded as a **P1 refinement** and not
  taken now.

## RD-02 · The operator-side security log (FR-046 – FR-049)

**Decision**: a new table **`public.security_events`**, written only by a security-definer
`audit.write_security_event(...)`, readable only by `app.is_platform_admin()`, append-only by the
same three mechanisms as `audit_log` (no grant, deny policies, trigger). Its tenant column is
**`target_tenant_id`** — deliberately not named `tenant_id`, and deliberately without a foreign key,
because a probe at an identifier that was never issued must still be recorded.

**Detection point**: the API's authorization layer, in four places — `active_tenant()` (not a
member, or suspended), `require_role()`, `require_scope()` (a Field Supervisor outside their scope),
and the repository layer's "no row in this tenant" that becomes `not_found`. **RLS refusals cannot
be the detection point**: a policy that filters a row returns zero rows and reports nothing, so
there is nothing to hook. Stating that plainly matters, because the alternative reading — that the
database notices — would leave FR-046 unimplemented while looking implemented.

**Not changing the refusal (FR-049)**: the write runs **after the response is determined**, as a
request-scoped background task in its own short transaction, never inside the caller's transaction,
which may be rolled back. A failure to write is logged and never raised. Because the write is not on
the response path, it adds no latency and cannot make a refused call distinguishable by timing.

**Alternatives considered**
- *Reuse `platform_audit_log`* — that table is the record of what the **operator** did. Mixing in
  refused third-party probes makes "who did what" ambiguous and couples two retention policies that
  spec `014` will deliberately set differently.
- *Write to the targeted tenant's `audit_log` with a flag* — forbidden outright by FR-048: a probe
  against one tenant must not be disclosed to that tenant's administrators as their own activity.
- *Structured log lines only* — FR-047 needs who, what, which tenant and when, answerable later;
  a log stream with no schema and no retention guarantee cannot be queried at Gate 3.

**Consequences**: proposed decision **D49**; a line in `security.md` §6; and Complexity Tracking
entries 1 and 2 in the plan, because the table is untenanted and its tenant reference is unkeyed.

## RD-03 · Erasure that leaves the audit trail intact (FR-043 – FR-045)

**Decision**: erasure operates on the **person record only**. `app.erase_person(user_id)` clears
`profiles.full_name` to a non-identifying placeholder, nulls `last_tenant_id`, and sets a new
`profiles.erased_at`. The platform path then replaces the address in `auth.users` with a unique
non-routable value and bans the account. **No audit row is read, written or touched**, so FR-040
holds with no exception.

The one change this forces on the design of record: `audit_log.actor_id` and
`platform_audit_log.actor_id` move from `ON DELETE SET NULL` to **`ON DELETE RESTRICT`**.

**Rationale**: FR-045 requires two erased people to stay distinguishable in the trail. The only
thing distinguishing them is the actor reference — a UUID that carries no identifying detail, which
is precisely why FR-043 requires an indirect reference. With `SET NULL`, deleting the `auth.users`
row collapses every erased actor to `NULL` and the trail silently loses the guarantee. `RESTRICT`
makes that deletion fail loudly instead. A delete that would destroy audit history **should** fail;
erasure in this product is pseudonymisation, not deletion, so nothing legitimate is blocked.

**Alternatives considered**
- *Keep `SET NULL` and rely on erasure never deleting the row* — a convention, enforced by nothing,
  guarding the one property the clarification session was held to protect. Supabase's dashboard
  offers a one-click user delete.
- *Copy a stable pseudonym into each audit row* — duplicates data into an append-only table and
  re-opens FR-043, which forbids copying actor attributes into the record.
- *Delete the audit rows with the person* — directly forbidden by FR-040 and FR-044.

**Consequence**: proposed decision **D50**; amend `p0-core-schema.md` §8. Whether erasure must be
offered at all remains conflict **C9** / action **A4**; this builds the capability so the audit
design cannot foreclose it.

## RD-04 · Withdrawing region scope when a Field Supervisor is re-roled (FR-036a)

**Decision**: a database trigger, `app.tg_withdraw_assignments_on_role_change()`, AFTER UPDATE OF
`role` on `memberships`: when the old role is `field_supervisor` and the new one is not, every live
assignment for that `(tenant_id, user_id)` is revoked by setting `revoked_at`, and **each revocation
writes its own audit row** with `reason: role_changed`. Returning the person to Field Supervisor
restores nothing — the revoked rows stay revoked and an administrator must grant scope afresh.

**Rationale**: FR-036a must hold whatever route the role change takes. The same change is reachable
from the tenant API, from `/platform/*` with the service role, and from a migration or a support
query — and the service role bypasses both RLS and the API's service layer. A trigger is the only
place that catches every route. Revoking rather than deleting keeps FR-036's "retained on record".

**Alternative considered**: enforce it in the membership service. Rejected — it would hold for one
of at least three routes, and the route it misses is the privileged one.

Two sibling integrity rules, from the specification's edge cases, land in the same decision:
`app.tg_assignment_role_guard()` refuses an assignment for a member whose role is not
`field_supervisor`, and `app.tg_membership_no_platform_admin()` with its mirror on `platform_admins`
refuses any attempt to hold both platform-admin status and a membership (FR-024, US4 scenario 5) —
including through `app.accept_invitation`, which is security-definer and so satisfies no policy.

**Consequence**: proposed decision **D51**; amend `p0-foundation-tables.md` §3, §6 and §7.

## RD-05 · No cache on the authorization path in P0/P1

**Decision**: `active_tenant()` reads `memberships` joined to `tenants` from the database on **every
request**, with no cache. `multi-tenancy.md` §3 permits an in-process cache of at most 30 seconds;
this plan declines it.

**Rationale**: FR-012 asks for two things of any cache — expiry within 30 seconds **and** immediate
discard when the underlying record changes. Across several API containers the second is impossible
without a cross-process signal, and adding one would mean new infrastructure (Principle VII) to
serve a performance need nobody has measured. Declining the cache makes FR-012 true vacuously and
makes FR-009's "effective on the next action" exact rather than bounded by a TTL. The cost is one
primary-key hit per request, which is what the architecture already budgets.

**Alternative considered**: a 30-second in-process TTL cache now. It satisfies half of FR-012 and
quietly breaks the other half the moment there are two replicas; the failure mode is a revoked
member who still works for up to 30 seconds on one container, which is the exact defect US2 exists
to prevent.

**Consequence**: proposed decision **D52**. The cache remains a single-place change behind
`active_tenant()` if measurement later justifies it, together with whatever signal FR-012 needs.

## RD-06 · One refusal path, so nothing distinguishes a probe from a miss

**Decision**: a cross-tenant identifier and an identifier that was never issued travel the **same
code path**. Every repository query is tenant-scoped by construction, so an identifier belonging to
another tenant returns zero rows exactly as an unknown one does, and the router raises `not_found`
from one place. Nothing branches on "this exists in another tenant", so no second path exists whose
latency or wording could differ. For tenant identifiers, `active_tenant()` runs a single query and
"no membership" and "no such tenant" both yield `tenant_not_member` 403 — satisfying FR-010's
requirement that the last two of its four outcomes cannot be told apart, while `tenant_suspended`
423 is reachable only by someone who already holds a membership.

**Verification** (`quickstart.md` §3.2): a pytest asserts the problem body and status are
byte-identical for a cross-tenant id and an unknown id on every route in the generated route table,
and a second test compares median latency across 200 paired samples. The timing claim is honestly a
same-code-path argument supported by a smoke measurement, not a constant-time proof; RD-02 keeps
the security-event write off the response path so it cannot become the thing that gives the
difference away.

## RD-07 · Where the rate-limit counters live

**Decision**: `public.auth_throttle` — `scope` (`email` | `origin`), `key_hash bytea`,
`window_start`, `failure_count`, `last_failure_at` — with a unique key on `(scope, key_hash,
window_start)`, a security-definer `app.throttle_check_and_count(...)` granted to `authenticated`,
and hourly `pg_cron` pruning. The table holds no address and no IP in the clear.

The distinct-address cap of FR-021d needs a second table, `public.auth_throttle_pairs` —
`(origin_hash, email_hash, window_start)` with a unique key on all three — because "how many
**different** addresses has this origin tried" is a cardinality question and a counter cannot
answer it. The pair rows carry two hashes and nothing else, are counted by origin and window, and
are pruned by the same hourly job.

**Rationale**: Postgres is already the queue and the audit store; Principle VII forbids new
infrastructure without a decision record, and a counter with an hourly window does not justify one.
Hashing the key means the table cannot be read as a list of addresses that have tried to sign in —
which would otherwise be an account-enumeration oracle sitting inside our own database.

**Alternative considered**: an in-process counter in the API. Rejected: it resets on deploy, is
per-replica, and the per-origin cap would be trivially bypassed by whichever replica the next
request lands on.

## RD-08 · Region hierarchy guard, and five problem slugs

**Decision**: `app.tg_region_no_cycle()` runs BEFORE INSERT OR UPDATE OF `parent_region_id`,
walking the ancestor chain in a loop bounded at nine iterations, and refuses a cycle, a depth over
eight, and a parent in another tenant with three distinguishable error codes. The depth cap matches
`app.region_descendants`'s recursion cap exactly, so the function can never be asked to walk a tree
deeper than it will traverse.

Five problem slugs join the catalogue **before it freezes**, because FR-038 requires a specific
documented reason rather than a generic failure, and because a slug added after the freeze is a
contract break:

| Slug | HTTP | Raised when |
|---|---|---|
| `region_hierarchy_invalid` | 422 | With `reason`: `cycle`, `depth_exceeded` or `cross_tenant_parent` (FR-032) |
| `region_in_use` | 409 | `DELETE /regions/{id}` with children or live assignments |
| `assignment_target_not_yet_supported` | 422 | `scope_type: "location"`, naming the later phase (FR-038) |
| `assignment_role_invalid` | 422 | Assignment for a member who is not a Field Supervisor (FR-033) |
| `platform_admin_conflict` | 409 | An attempt to hold platform-admin status and a membership (FR-024) |

**Consequence**: proposed decision **D53**; amend `p0-auth-and-contract.md` §4. One slug carrying a
machine-readable `reason` was chosen over three slugs for the hierarchy failures, so the client
branches on one case and reads the detail, and FR-032's three refusals stay distinguishable.

---

## Already decided, and therefore not researched

| Question | Settled by |
|---|---|
| Five-value membership enum plus a platform-admin row | D36 · `roles-and-permissions.md` §1 |
| Two audit tables rather than a nullable `tenant_id` | D37 · `p0-core-schema.md` §8 |
| `has_membership` beside `is_member`, so 403 and 423 differ | D38 · `multi-tenancy.md` §4 |
| Invitation acceptance split into two calls for a person with no account | D39 · `invitations.md` §2 |
| Region-only assignment scope until P2, store scope refused with the final request shape | D40 / A19 · `roles-and-permissions.md` §3 |
| Data API off, `anon` holds nothing in `public` | D41 / A18 · `p0-core-schema.md` §4 |
| One bilingual template for Supabase-sent auth mail | D42 / A18 · `p0-auth-and-contract.md` §3 |
| `pgtap` installed by migration in every environment | D43 / A18 |
| Region depth cap of eight levels | `p0-core-schema.md` §7 · `p0-foundation-tables.md` §6 |
| Magic-link lifetime of one hour; minimum password length of ten | `p0-auth-and-contract.md` §2 (FR-017's breach half: see **EC-02**) |
| Opaque, unguessable identifiers | `gen_random_uuid()` primary keys throughout |
| `api_user` with `noinherit`, no `BYPASSRLS`, created by script not migration | D18 · `p0-core-schema.md` §9 |
| Python interpreter fallback rule | `p0-monorepo-and-ci.md` §4 — scaffold work, outside this spec |

## Sources

Supabase documentation, read 2026-12-03:

- [Auth Hooks](https://supabase.com/docs/guides/auth/auth-hooks) — the per-plan availability table
- [Password Verification Hook](https://supabase.com/docs/guides/auth/auth-hooks/password-verification-hook) — inputs, outputs, and the note that it runs on unauthenticated requests
- [Rate limits](https://supabase.com/docs/guides/auth/rate-limits) — which limits exist and what each is keyed on
- [Password security](https://supabase.com/docs/guides/auth/password-security) — leaked-password protection and its plan requirement
- [Pricing](https://supabase.com/pricing) — plan feature comparison

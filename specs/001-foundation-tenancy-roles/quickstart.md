# Quickstart — Validating the Foundation

**Feature**: `001-foundation-tenancy-roles` · **Date**: 2026-12-03 · **Plan**: [plan.md](./plan.md)

How to run this feature and prove it works end to end. Entities are in
[data-model.md](./data-model.md); the interfaces are in [contracts/](./contracts/); the decisions
behind both are in [research.md](./research.md). Nothing is duplicated here.

---

## 1. Prerequisites

| Needed | Why | Blocked on |
|---|---|---|
| Monorepo scaffold and CI (P0.1, P0.2) | There is nowhere to put a migration until it exists | Scaffold work, outside this spec |
| Node 22 LTS, pnpm, Docker | Local Supabase stack | — |
| Python 3.15 (or 3.14 under the fallback rule) + uv | API and tests | The wheel check of `p0-monorepo-and-ci.md` §4 |
| Supabase CLI, pinned, invoked as `pnpm supabase` | Laptops and CI run the same binary | — |
| A Supabase **dev** project, configured per `p0-auth-and-contract.md` §2 | Hosted verification of auth behaviour | — |
| Resend DNS, SPF, DKIM, DMARC and keys | The Gate 0 email criterion | Actions **A2**, **A5** |
| **Production on the Pro plan** | FR-017's breach-password check is unavailable on Free | Action **A23**, **approved 2026-12-03** — see research EC-02. **Not a Gate 0 blocker**; blocking at Gate 3 / R1 and for the customer pilot |

## 2. Running it locally

```bash
pnpm install --frozen-lockfile     # web + api-client
uv sync                            # api + worker + py-core
pnpm supabase start                # local Postgres 17, Auth, Storage
pnpm db:reset                      # drop, apply all 14 migrations in order, run seed.sql
pnpm db:test                       # pgTAP
pnpm dev                           # api on :8000
```

`pnpm db:reset` is the same command CI runs, which is what keeps "migrations apply clean from
scratch" from quietly ceasing to be true — SC-012.

Two steps are **not** migrations, because each needs a value that must never enter version control.
Run each once per project and record it in the runbook:

```bash
psql "$DATABASE_URL" -v api_user_password="<entered by the product owner>" \
  -f supabase/scripts/create_api_user.sql          # P0.9 — FR-052
psql "$DATABASE_URL" -v user_id="<the product owner's auth user id>" \
  -f supabase/scripts/bootstrap_platform_admin.sql # P0.10 — FR-051
```

Without the second, no tenant can be created and no `/platform/*` route can be exercised.

The seed gives two active tenants, one suspended tenant, one person per role in each, a region tree
eight levels deep in one of them, and one person who is a member of two tenants with a different
role in each — the fixture US1 scenario 2 and US4 scenario 2 need.

## 3. Proving it

Four layers, written in this order, because a security rule's test is written and failing before the
rule exists (Principle III, and Principle IX for the delegated paths).

### 3.1 pgTAP — `pnpm db:test`

`000_setup.sql` creates a `tests` schema with four hand-written helpers —
`tests.create_user(email)`, `tests.create_tenant(slug, status)`, `tests.join(tenant, user, role)`
and `tests.authenticate_as(email)` — deliberately not pulled from dbdev, to keep the harness free of
a third-party database dependency.

| File | Asserts | Proves |
|---|---|---|
| `010_grants` | `anon` has zero privileges on every table in `public` and no `usage` on the schema; `authenticated` has no `insert`/`update`/`delete` on either audit table or on `security_events`; **no `select` on `invitations.token_hash`**; no `select` on `auth_throttle` | FR-004, FR-040 |
| `011_tenants` | `tenants` has RLS, its four named policies, `select` through **`has_membership`** rather than `is_member`, and `insert`/`delete` denied outright | FR-011, FR-050 |
| `015_connection_role` | `api_user` exists with `noinherit`, is a member of `authenticated` **and nothing else**, holds no `rolbypassrls`; no application role holds `rolsuper` | FR-052 |
| `020_rls_coverage` | Generated over `pg_class`: every table in `public` has RLS enabled and **exactly four** policies, named by convention, each `TO authenticated`; every table carries `tenant_id` **or** appears in the seven-name untenanted allow-list | FR-005, **SC-002** |
| `030_isolation` | Table-driven over every tenant-owned table × all five roles: a member of tenant A cannot select, insert, update or delete a tenant-B row | FR-002, **SC-001** |
| `035_non_member` | A person with no membership sees nothing anywhere; `anon` sees nothing anywhere | FR-004 |
| `040_suspended_tenant` | A member of a suspended tenant reads no business data **but can still read `tenants.status`** | FR-011, **SC-004** |
| `050_tenant_immutability` | `update … set tenant_id = <other>` fails on every tenant-owned table | FR-001 |
| `060_composite_fk` | A region parented into another tenant fails; an assignment pointing at another tenant's region fails; an invitation superseded by another tenant's fails | FR-006 |
| `070_helpers` | `is_member` vs `has_membership` on active and suspended tenants; `has_role` for each of the five roles; `region_descendants` depth cap and tenant confinement; **the cycle and depth trigger**; `in_assigned_scope` true only for live assignments | FR-010, FR-032, FR-034 |
| `080_last_owner` | The last owner can be neither deleted nor downgraded; an admin cannot re-role or remove an owner; with two owners both operations succeed; **two concurrent downgrades leave exactly one owner** | FR-028, FR-030, **SC-008** |
| `090_audit_append_only` | `update` and `delete` on both audit tables and on `security_events` fail for owner, admin **and the table owner**; `audit.write` inserts; the action regex rejects a malformed action | FR-040, **SC-009** |
| `100_invitations` | The one-live-per-email partial index; the 7-day window; the 32-byte hash check; `accept_invitation` rejects expired, revoked, superseded, accepted, unknown and wrong-address tokens **with an identical error**; two concurrent accepts create exactly one membership | FR-014 |
| `110_profiles` | A colleague in a shared active tenant can read `full_name`; a stranger cannot; the `auth.users` trigger creates exactly one profile | FR-022 |
| **`120_assignment_integrity`** | An assignment for a non-supervisor is refused; re-roling a supervisor revokes every live assignment **and writes one audit row each**; returning them to the role restores nothing; a store-level target is refused by the CHECK | FR-033, FR-036, FR-036a, FR-038 |
| **`130_platform_admin_exclusivity`** | A platform admin cannot be given a membership, through `accept_invitation` either; a member cannot be made a platform admin; a platform admin reads no business data | FR-024, FR-027 |
| **`140_erasure`** | `app.erase_person` leaves every audit row byte-identical; two erased people stay distinguishable by actor reference; the account survives, disabled; deleting an `auth.users` row that has audit rows **fails** | FR-043 – FR-045a |

`010_grants` and `020_rls_coverage` are catalogue queries, not per-table assertions, so a table
added in P2 without policies, or with an `anon` grant, fails the suite **the day it is written** —
without anyone having to remember to extend the test. That is what makes SC-002 mean something.

### 3.2 pytest — `uv run pytest`

| Suite | Asserts | Proves |
|---|---|---|
| `test_pipeline` | Missing `X-Tenant-Id` → 400 and **never** a default tenant; a tenant the caller does not belong to → 403; a tenant that does not exist → **the identical 403**; a suspended tenant → 423; an unknown or other-tenant id → 404; an expired token → 401 | FR-007, FR-010, **SC-003** |
| `test_cross_tenant_sweep` | Generated over the route table: a tenant-A token against tenant-B ids on every operation → 403 or 404, and the body is **byte-identical** to the unknown-id response | FR-003, **SC-001** |
| `test_timing` | Median latency over 200 paired samples of (cross-tenant id, unknown id) differs by **under 10%**, and the two bodies are byte-identical | FR-003, FR-003a, FR-049 |
| `test_role_matrix` | Every cell of §3 of [contracts/http-api.md](./contracts/http-api.md), for all five membership roles, on every operation of this surface — no cell untested | FR-026, **SC-006** |
| `test_revocation` | While a person is acting: change their role → the next request is refused; remove the membership → "not a member"; suspend the tenant → 423. **No sign-out, and no TTL allowance** | FR-008, FR-009, FR-012, **SC-003** |
| `test_scope` | A supervisor assigned partway down an eight-level tree reaches everything beneath and nothing outside; with no assignment reaches nothing; a withdrawn assignment stops working on the next request | FR-034, FR-035, FR-036, **SC-007** |
| `test_no_self_registration` | Every self-service route the deployment exposes is attempted; **zero** accounts are created | FR-014, FR-015, **SC-005** |
| `test_throttle` | The eleventh attempt for one address within the hour is refused; the delay escalates after the fifth; **the twenty-first distinct address from one origin is refused, while twelve attempts across six addresses — the shared-office case — are not**; **no response reveals whether the address exists**; the refusal clears by itself with no administrator | FR-021, FR-021a–d, **SC-013** |
| `test_auth_routes` | A wrong password and an unknown address return one identical body; a `redirect_to` outside the allow-list is refused; a successful sign-in records the strength of authentication and no address; **sign-in returns a usable session in under 1 second at the median over 50 attempts** | FR-016, FR-019, FR-020, **SC-010** |
| `test_security_events` | Every refused cross-tenant and out-of-scope attempt lands in `security_events` with who, what, which tenant and when; **none** appears in the targeted tenant's `audit_log`; the response is unchanged by the write; a probe at a tenant id that does not exist is still recorded | FR-046 – FR-049, **SC-014** |
| `test_audit_coverage` | Every membership, role, region, assignment, tenant-setting and tenant-status change produces exactly one audit row; CSV export round-trips | FR-039, FR-042 |
| `test_ownership` | Transfer promotes before demoting, so the tenant has an owner at every instant | FR-029 |
| `test_contract` | The four contract assertions of [contracts/http-api.md](./contracts/http-api.md) §5 | — |

Coverage gate: ≥ 80 % lines on `packages/py-core/domain` and `services`.

### 3.3 Hosted verification on dev — the Gate 0 evidence

| Criterion | How | Requirement |
|---|---|---|
| Migrations apply clean from scratch | A recorded `supabase db reset` against the dev project, output filed with the gate record | SC-012 |
| pgTAP green on the hosted project | `supabase test db` against dev | SC-001, SC-002 |
| **Supabase advisors report zero errors** | Advisor run on dev, output filed | **SC-011** |
| Self-service sign-up is impossible | Attempt `/auth/v1/signup` directly against the project; expect refusal with sign-ups disabled | FR-014, SC-005 |
| Anonymous identity is impossible | Attempt an anonymous sign-in; expect refusal | FR-015 |
| Magic link expires in one hour | Issue one, wait past the lifetime, attempt it | FR-018 |
| Password policy | A 9-character password is refused. **The breach check is verified on the first Pro project, not on dev** — research EC-02 | FR-017 |
| Redirect allow-list | A sign-in redirect to an unlisted destination is refused | FR-020 |
| Data API is off | `GET` the REST endpoint for a known table; expect no data path at all | FR-004 |
| Email | A test invitation in the recipient's language, plus magic-link and password-reset mail as the **one bilingual template**, received and captured | D42 |
| Contract frozen | `contracts/openapi.foundation.json` committed, the `contract` job green | — |

### 3.4 End-to-end — deferred to spec `003`, deliberately

This feature ships no screen, so there is no UI for Playwright to drive. The journeys are wired in
P0 and the EN/AR specs land with spec `003`; the debt is named here so it cannot be forgotten.

| Story | Proven here by | E2E journey lands with |
|---|---|---|
| US1 — a tenant's data is invisible to every other tenant | `030_isolation`, `test_cross_tenant_sweep`, `test_timing`, `test_security_events` | `003` |
| US2 — access reflects today's permissions | `test_pipeline`, `test_revocation` | `003` |
| US3 — accounts exist only by invitation | `test_no_self_registration`, `test_throttle`, §3.3 | `002`, `003` |
| US4 — six roles, enumerated permissions | `test_role_matrix`, `130_platform_admin_exclusivity` | `003` |
| US5 — a supervisor sees only their assigned area | `test_scope`, `120_assignment_integrity`, `070_helpers` | `002` (assignment screens) |
| US6 — a tenant never loses its last Owner | `080_last_owner`, `test_ownership` | `002` (members screen) |

## 4. Walking through it by hand

The quickest way to see US1, US2, US5 and US6 with your own eyes, after `pnpm db:reset` and
`pnpm dev`. Every call needs `Authorization: Bearer <jwt>` and, except where noted, `X-Tenant-Id`.

1. **Sign in** — `POST /auth/sign-in` as the Owner of tenant A from the seed. Note the token.
2. **See your tenants** — `GET /me`, with **no** `X-Tenant-Id`. Expect every membership with its
   tenant's status.
3. **Omit the header** — `GET /members` without `X-Tenant-Id`. Expect **400
   `tenant_header_missing`**, never a default tenant.
4. **Cross the boundary** — `PATCH /regions/{a-region-id-from-tenant-B}` (any valid body, e.g.
   `{"name_en": "probe"}`) with tenant A's header; there is no `GET /regions/{id}`.
   Expect **404 `not_found`**, and the same body as for a UUID that was never issued. Then, as a
   platform admin, read `security_events`: the refusal is there. Read tenant B's `GET /audit-log`:
   it is not.
5. **Probe a tenant that does not exist** — any route with a random UUID in `X-Tenant-Id`. Expect
   **403 `tenant_not_member`**, identical to a real tenant you do not belong to.
6. **Suspended** — sign in as the member of the suspended tenant. Sign-in succeeds; `GET /tenant`
   returns **423 `tenant_suspended`** and `GET /me` still shows the tenant and its status.
7. **Scope** — as an Admin, `POST /assignments` for the seeded Field Supervisor on a region partway
   down the tree. As that supervisor, `GET /assignments`: their own row. Now `POST /assignments`
   with `scope_type: "location"`: **422 `assignment_target_not_yet_supported`**, naming the later
   phase.
8. **Re-role** — as the Admin, `PATCH /members/{supervisor}` to `viewer`. Then `GET /assignments`
   with `include_revoked=true`: every assignment is revoked, and `GET /audit-log` shows one
   `assignment.revoked` row per assignment with `reason: role_changed`. Put them back to
   `field_supervisor`: nothing is restored.
9. **Last owner** — `PATCH /members/{the only owner}` to `analyst`. Expect **409
   `last_owner_protected`**. `POST /members/transfer-ownership` to another member, then repeat:
   it succeeds.
10. **Hierarchy** — `PATCH /regions/{id}` setting its parent to one of its own descendants. Expect
    **422 `region_hierarchy_invalid`** with `reason: cycle`. Add a ninth level: `reason:
    depth_exceeded`.
11. **Throttle** — `POST /auth/sign-in` with a wrong password eleven times for one address. The
    sixth onwards is slower; the eleventh is **429 `rate_limited`** with `Retry-After`. Repeat
    against an address that has no account: the same body, in the same order, revealing nothing.
    Then try one password against twenty-one different addresses from the same machine: the
    twenty-first is refused by the distinct-address cap, well before a hundred attempts.
12. **Append-only** — as the data store's own owner, `UPDATE audit_log SET action = …`. It fails.

## 5. Definition of Done for this feature

- [ ] All 17 pgTAP files green from an empty database, on the local stack **and** on dev
- [ ] All 13 pytest suites green; ≥ 80 % lines on `py-core/domain` and `services`
- [ ] Supabase advisors on dev report **zero errors** (SC-011)
- [ ] `contracts/openapi.foundation.json` committed; `contract` and `client-drift` jobs green
- [ ] `api_user` and the first `platform_admins` row exist in dev, both asserted by pgTAP
- [ ] Auth configuration applied to dev and filed as a reviewed checklist with the gate record
- [ ] The six proposed decisions **D48 – D53** are recorded in `docs/open-items.md`, and the four
      design documents they amend are updated
- [ ] FR-017 split verified: the 10-character minimum refused on dev at Gate 0; **A23's production
      items (Pro plan, protection enabled, breached password refused on all three password-setting
      paths) tracked to Gate 3 / R1, where they are blocking**
- [ ] `/speckit-analyze` reports zero CRITICAL issues; `/speckit-converge` shows no unbuilt work
- [x] E2E journeys for US1 – US6 carried forward into specs `002` and `003`, as listed in §3.4

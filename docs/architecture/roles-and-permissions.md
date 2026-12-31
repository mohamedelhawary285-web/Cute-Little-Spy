# Roles, Permissions and Assignment Scope

**Version:** 1.2 · **Date:** 2026-12-28 · Decisions: D24, D25, D27, **D36**, **D40**, **D77–D79**. ADR 0002, ADR 0020.
Supersedes the four-role model in `docs/feature-briefs/001-foundation-tenancy-auth.md`.

**v1.2 (28 Dec)** gives the Field Supervisor their regions: scoped reads and writes of market data
(ADR 0020), and a row for regions and assignments.

**v1.1 (2 Dec)** removes the "(if project member)" qualifier that made project membership a
condition of access, contrary to **D25** (rule 6 in §2); records the P1/P2 split of assignment
scope (**D40**) in §3; and states the five-value enum plus platform-admin row relationship
(**D36**) in §1.

## 1. Roles

**Six product roles are five membership values plus one platform-admin row (D36).**
`memberships.role` is a **five**-value enum — `owner`, `admin`, `analyst`, `field_supervisor`,
`viewer`. Platform Super Admin is a row in `platform_admins` and **must not** be representable as a
membership: a sixth enum value would be one that can never legally appear in `memberships.role`,
and the first thing it would need is a CHECK constraint forbidding it. Roles are never compared
ordinally; authorization always uses `app.has_role(tenant, roles[])` with an explicit array.

| Role | Scope | Purpose |
|---|---|---|
| **Platform Super Admin** | Platform-wide, not a tenant member | Tenant lifecycle, users, usage, AI configuration, job health. No tenant business data by default |
| **Company Owner** | One tenant | Everything in the tenant, including ownership transfer and deletion of tenant data |
| **Company Admin** | One tenant | Members, invitations, tenant settings, all business data, approvals |
| **Analyst** | One tenant | All business data, uploads, approvals, research projects, reports |
| **Field Supervisor** | Assigned regions and/or stores | Store visits, observations and market data of those regions; submits for review; requests corrections. Cannot approve |
| **Viewer** | One tenant | Read approved data, view dashboards, export |

A user holds exactly one role per tenant, and may hold different roles in different tenants.

## 2. Permission matrix

`—` none · `R` read · `C` create · `U` update · `D` delete · `A` approve/reject · `S` limited to
assigned scope · `own` only rows the user created

| Area | Platform Super Admin | Company Owner | Company Admin | Analyst | Field Supervisor | Viewer |
|---|---|---|---|---|---|---|
| **Tenant-level access** (settings, currency, locale, AI toggles) | lifecycle only (create, suspend, reactivate) | R U | R U | R | — | R |
| **Company management** (our company profile) | — | R C U D | R C U D | R C U | R | R |
| **Competitor management** | — | R C U D | R C U D | R C U D | R approved | R |
| **Products, features and prices** | — | R C U D | R C U D | R C U D | R approved | R |
| **Branches, branch pictures, regional market share** | — | R C U D | R C U D | R C U D | R S, C S, R own, U own on correction | R |
| **Headcount, messaging, reviews, revenue** | — | R C U D | R C U D | R C U D | — | R |
| **Uploads** | metadata + job status (all tenants) | R C U D | R C U D | R C U D | C S, R own | R |
| **Field submissions** (visits, observations) | — | R C U D | R C U D | R C U D | C S, U own drafts, submit; no U/D after submit | R |
| **Approval and rejection** | — | A | A | A | — | — |
| **Correction requests** | — | C R | C R | C R | C (in scope), respond on own | R |
| **Research projects** | — | R C U D | R C U D | R C U D | R S | R |
| **Campaigns** | — | R C U D | R C U D | R C U D | — | R |
| **Promotions** | — | R C U D | R C U D | R C U D | with a region or branch: R S, C S, R own, U own on correction | R |
| **Regions and assignments** | R | R C U D | R C U D | R | own assignments | — |
| **Reports** | — | R C U D | R C U D | R C U D | R S | R, export |
| **Member management** | users across tenants (disable, resend invite) | R C U D + transfer ownership | R C U D (not Owners) | R | — | — |
| **Platform administration** | full | — | — | — | — | — |

Rules that override any cell above:

1. **No self-approval.** No role may approve or reject a record it submitted or last edited —
   including Owner and Admin. Enforced by a database trigger and by the API.
2. **Field Supervisors never approve**, in any scope, even for records they did not submit.
3. **Viewers see approved data only.** Draft, submitted and rejected records are invisible to them.
4. **Owner is irreducible.** A tenant always has at least one Owner; the last Owner cannot be
   removed or downgraded.
5. **Approvers must be in scope** for the record's store or region when the record came from a
   field submission.
6. **Project membership is never an access condition (D25).** Research projects are shared across
   the whole tenant and are organisational containers, not a security boundary. `project_members`
   decides what the interface puts in front of someone and may filter a query; it can **never**
   widen access, and **no role's access is gated on being a project member**. The Field Supervisor
   cell above reads `R S` — assigned-scope narrowing only — and the earlier
   "(if project member)" qualifier has been removed because it made project membership a condition
   of access, which D25 forbids. No RLS policy consults `project_members`.

## 3. Assignment model

Field Supervisors are restricted to the regions and stores they are assigned to. Assignments are
data, not configuration, and are enforced in the database.

```
regions
  tenant_id, id, name_en, name_ar, parent_region_id (nullable, self FK within tenant),
  country, geom (optional polygon), created_by, created_at
  UNIQUE (tenant_id, id)

user_assignments
  tenant_id, id, user_id, scope_type ('region' | 'location'),
  region_id (nullable), location_id (nullable),
  can_submit boolean default true, assigned_by, created_at, revoked_at
  CHECK (num_nonnulls(region_id, location_id) = 1)       -- exactly one target
  FOREIGN KEY (tenant_id, user_id)     REFERENCES memberships (tenant_id, user_id) ON DELETE CASCADE
  FOREIGN KEY (tenant_id, region_id)   REFERENCES regions   (tenant_id, id)
  FOREIGN KEY (tenant_id, location_id) REFERENCES locations (tenant_id, id)   -- P2 only; see below
  UNIQUE (tenant_id, user_id, region_id, location_id)
```

A user may hold several assignments, mixing regions and individual stores. `locations` gains a
nullable `region_id` (composite FK) so that a region assignment resolves to stores.

**Store-level assignments arrive in P2, not P1 (D40, conflict C10).** `locations` is created in
**P2.1**, so the composite foreign key on `location_id` cannot exist before then — and a
`location_id` column with no composite foreign key is exactly how a dangling cross-tenant reference
gets created. P0 therefore ships the column together with a
`CHECK (location_id is null)` constraint, which the P2 migration drops in the same file that adds
the foreign key. The consequences, all of them deliberate:

- **P1 delivers region assignments only**, enforced at both the API and SQL layers.
- `POST /assignments` returns **422** for `scope_type: "location"` until P2.3. The contract is
  final; only the behaviour is temporary, and it is documented and tested rather than implicit.
- The **Gate 1** exit criterion reads "**region** assignment scope enforced at API and SQL"; store
  scope is a **Gate 2** criterion.
- Nothing is dropped. Store scope moves to P2 with the table it depends on. This is a sequencing
  consequence of hybrid delivery, not a scope cut.

**Approved by the product owner on 2026-12-02** as action **A19** (decision **D40**, conflict
**C10**, both closed).

Scope resolution, used by both API and RLS:

```sql
app.in_assigned_scope(p_tenant uuid, p_location uuid) returns boolean
-- true when the caller has a live assignment to p_location directly,
-- or to a region that contains p_location (recursive through parent_region_id)
```

Deleting an assignment takes effect on the next request. Revoked assignments are kept
(`revoked_at`) for audit, and are excluded from scope resolution.

## 4. Where each rule is enforced

| Rule | FastAPI | Postgres | Frontend |
|---|---|---|---|
| Role required for the operation | `require_role()` dependency | RLS policy `app.has_role()` | hides controls |
| Assignment scope on read | query filter via scope resolution | RLS policy `app.in_assigned_scope()` | hides out-of-scope data |
| Assignment scope on write | `require_scope()` on the target store | RLS `WITH CHECK` on insert/update | — |
| No self-approval | explicit check in the approval service | `BEFORE UPDATE` trigger on state transition | hides Approve button |
| No edit after submit | state-machine guard | transition function rejects | read-only form |
| Tenant suspended | `active_tenant()` dependency returns **423**, distinguished from 403 by `app.has_membership()` (D38) | `app.is_member()` includes status, so data policies refuse; `app.has_membership()` still permits reading `tenants.status` | the suspension message is shown rather than a generic error |
| Project membership | **not an authorization input** — it may only filter a list the caller already sees | **no RLS policy consults `project_members`** (D25) | project selector narrows the view; "No project" is always valid |

Frontend visibility is a convenience, never a control. Every enforcement test exercises the API
directly with a token whose role or scope should fail, and separately exercises SQL as that user.

## 5. Required tests

- Matrix-driven: for each of the 6 roles × 12 areas, an API test asserting allowed operations
  succeed and disallowed ones return 403.
- Self-approval attempt by each of Owner, Admin, Analyst → 409 and no state change.
- Field Supervisor: submit in scope succeeds; submit out of scope fails; read out of scope returns
  no rows at both API and SQL level; edit after submit fails.
- Region-tree resolution: assignment to a parent region grants its child stores; revoking it
  removes access immediately.
- Last-Owner protection: removal and downgrade both fail, **under concurrency too** — two
  simultaneous downgrades serialise on the owner rows rather than both reading "two owners" and
  both succeeding.
- **Project membership grants nothing (D25):** adding a user to a project gives them no access they
  did not already hold, and removing them hides nothing their tenant role otherwise permits.
  Asserted at both the API and SQL levels, for every role.
- **Assignment scope in P1 (D40):** `POST /assignments` with `scope_type: "location"` returns 422;
  region assignments succeed and are enforced at API and SQL. After P2.3, store targets succeed and
  the 422 test is replaced by a scope test.

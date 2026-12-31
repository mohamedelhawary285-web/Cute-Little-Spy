# Security Architecture

**Version:** 1.1 · **Date:** 2026-12-02 · Constitution Principles I, VI, IX.

**v1.1 (2 Dec)** applies the P0 design findings: threat **T1b** and §7's Data-API position
(**D41**), the two-table audit split and its three-way append-only enforcement (**D37**), the
migration-1 `anon` privilege baseline as T1's backstop, and §8's separation of the selected hosting
region from the residency approval that is still outstanding.

## 1. Threats this design is built against

| # | Threat | Primary control | Backstop |
|---|---|---|---|
| T1 | A user reads another tenant's data | RLS on every tenant table, evaluated from `memberships` | API tenant resolution; composite FKs; **the migration-1 privilege baseline that revokes `anon`'s default grants and `usage on public`, asserted over the whole catalogue by pgTAP `010_grants`** (`database.md` §10) |
| T1b | **An anonymous internet request reaches a table directly through PostgREST** | **The Supabase Data API is disabled — exposed schemas: none — in all three projects (D41, approved 2026-12-02, action A18)**, so there is no public database endpoint to defend. Safe because D10 means the browser never queries Postgres | The `anon` privilege baseline above; RLS on every table, which stays load-bearing regardless |
| T2 | A stale or forged token keeps revoked access | membership read from the database per request (D19) | tenant status check; ≤30 s cache with invalidation |
| T3 | A Field Supervisor reaches stores outside their assignment | `require_scope()` in the API | RLS `app.in_assigned_scope()` |
| T4 | Someone approves their own submission | approval service check | database trigger on the transition |
| T5 | Unreviewed or fabricated data reaches a dashboard or an AI answer | `v_approved_*` views are the only read path | lifecycle trigger; retrieval runs as the caller |
| T6 | A malicious upload executes or exfiltrates | magic-byte and size validation, private buckets, signed URLs | no file is ever executed; parsers run in the worker |
| T7 | Instructions hidden in an uploaded document steer the AI | retrieved content is delimited and declared data | the assistant has no write tools |
| T8 | A secret leaks into the repository, a log or a response | secrets only in env, GitHub environment secrets and Vault | log scrubbing; log-scan tests; pre-commit secret scan |
| T9 | A compromised API container reads the whole database | `api_user` may only assume `authenticated` (D18) | service role confined to the worker, `/platform/*` and one invitation function |
| T10 | Platform admin quietly reads customer data | no business-data access by default | break-glass requires a recorded, time-boxed grant |
| T11 | Enumeration of invitations or users | identical generic errors; rate limits | tokens stored hashed |
| T12 | A delegated AI-written change introduces an isolation flaw | Principle IX: security code is never delegated | review by Claude Code; cross-tenant suite in CI |

## 2. Authentication

Supabase Auth with email + password (minimum 10 characters, letters and digits) and magic link.
Public sign-up is disabled: tenants are created by the Platform Super Admin, and everyone else
arrives by invitation (`invitations.md`). Email confirmation on; OTP and magic-link lifetime 1 h.
Redirect allow-list limited to `localhost:3000`, `dev.littlecutespy.app`, `staging.littlecutespy.app`
and `littlecutespy.app`. JWTs are verified against the project JWKS using asymmetric keys.

A sign-in lasts until 7 days without use, and never longer than 30 days (**D74**). A new password
signs out every other device (**D75**).

**The visitor's address.** Sign-in and invitation limits count per internet address, but every
request reaches the API from the web server. So the web server reads the address from the one header
the edge overwrites (`CLIENT_ADDRESS_HEADER`) and forwards it as `X-Client-Address`, together with
`X-Web-Proxy-Secret`. The API believes it only when that secret matches and the value is an IP
address; otherwise it uses the connecting address. Neither header is ever logged. On each hosted
project, confirm that a made-up header from outside is ignored (`infrastructure.md`).

## 3. Authorization

Three independent layers (Next.js server-side, FastAPI dependencies, Postgres RLS) as set out in
`multi-tenancy.md` §4. The rule that makes it meaningful: **no layer is allowed to assume another
one already checked.** Tests exercise the API and SQL layers directly, not only through the UI.

## 4. Secrets

| Secret | Lives in | Never in |
|---|---|---|
| Supabase service-role key | worker and API runtime env (injected at deploy) | repository, frontend bundle, logs |
| `api_user` database password | API runtime env | repository, logs |
| Resend API keys (dev, prod) | Supabase SMTP field, API runtime env, GitHub environment secrets | repository, chat, logs |
| AI provider keys | runtime env (platform) or Supabase Vault (per tenant) | application tables, logs, API responses |
| Invitation raw tokens | the recipient's email; after the link is opened, an httpOnly cookie of that browser (D73) | database (hash only), logs, audit rows, API responses. `apps/api/tests/_secret_watch.py` checks every API test for it |

`.env*` is git-ignored; a pre-commit secret scan and a CI scan both run. The product owner enters
Resend and provider keys personally; Claude never handles key values.

## 5. Uploads and storage

Private buckets `uploads`, `logos`, `exports`, `field-photos`. Path always begins with the
tenant id, and `storage.objects` policies require membership in that tenant plus the role from the
permission matrix; field photos additionally require assignment scope. **Location data (D70):** product and branch pictures go in the private bucket `market-images` (10 MB; JPEG, PNG or WebP) with EXIF and GPS removed. Photos in `field-photos` keep their GPS for nearest-store matching (P2.5); their privacy decision is A37. Validation: extension and
declared MIME on request, **magic bytes** on completion, 50 MB cap, SHA-256 deduplication. Access
only through short-lived signed URLs. No upload is ever served from the application origin, and
nothing uploaded is executed.

## 6. Audit

Audit is **two** tables (**D37**): **`audit_log`**, whose `tenant_id` is `NOT NULL` like every
other tenant-owned table, and **`platform_audit_log`** for platform-wide actions that have no
tenant — disabling a user, changing AI provider configuration. A single table with a nullable
`tenant_id` is not an acceptable shortcut around Principle I.

Both are append-only, enforced **three** ways so that neither the table owner nor the service role
can rewrite history: no `UPDATE` or `DELETE` grant to anyone, deny policies for those two commands,
and an `app.tg_append_only()` trigger. Inserts go only through `audit.write()` and
`audit.write_platform()`, which are security-definer and therefore not blocked by the deny policy.

Recorded: sign-in, invitation lifecycle, membership and role change, assignment change, every
review transition, approved-record edit and delete, export, AI configuration change, tenant
settings change, every `/platform/*` action, every service-role write. Entries carry actor, tenant
(where there is one), action, entity, metadata and IP. Action strings are a closed set declared in
`packages/py-core/domain/audit_actions.py`, with a regex CHECK on the column and a pytest assertion
that every string reaching `audit.write` is a member of the set. `record_reviews` and
`record_history` give the data-level trail. Tenant Admins read their tenant's `audit_log`; the
Platform Super Admin reads both tables.

**D49 (proposed): refused access is recorded separately, and never to the tenant that was probed.**
`public.security_events` is a third, operator-side table, read only by
`app.is_platform_admin()` and append-only the same three ways. It records the four refusals the
**application** decides — not a member, role refused, out of assigned scope, and an identifier
belonging to another tenant — with who attempted it, what was attempted, which tenant was targeted
and when. Three consequences follow and none of them is negotiable: nothing it records appears in
the targeted tenant's `audit_log`, because telling a tenant that someone probed them is itself a
disclosure (FR-048); its `target_tenant_id` carries **no** foreign key and is deliberately not
named `tenant_id`, so a probe at an identifier that was never issued still records (FR-047); and
refusals the data store produces by filtering rows out of a result are **not** recorded, because
counting them would require an existence check that FR-003 forbids (FR-046a). The write happens
after the response, in its own transaction, and a failure to write is logged and never raised
(FR-049).

## 7. Transport and application hardening

**The Supabase Data API is off.** Exposed schemas are set to **none** in all three projects
(**D41**, approved 2026-12-02 under action A18), so PostgREST serves no endpoint. This follows from **D10**: the
browser never queries Postgres and Supabase JS is used for authentication only, which touches the
`auth` schema. Switching it back on would re-expose every table in `public` to an anonymous,
internet-facing endpoint and would make RLS the only remaining control, so it is a decision, never
a configuration convenience. Recorded here and in `infrastructure.md` §1.

HTTPS only — `littlecutespy.app` is in the HSTS preload list, so there is no HTTP path even in
development. HSTS, CSP (no inline script beyond framework-required nonces), `X-Content-Type-Options`,
`Referrer-Policy`, frame-ancestors none. Cookies `Secure`, `HttpOnly`, `SameSite=Lax`. Rate limits
on auth, invitation, upload-complete, export and AI endpoints, per IP and per tenant. Request body
limits. CORS restricted to the known web origins.

## 8. Data protection and residency

Data at rest in Supabase `eu-central-1` (Frankfurt), encrypted by the platform; TLS in transit.
Compute in Bunny Magic Containers Frankfurt. Personal data in scope: user names and emails,
invitation emails, uploaded files, field photos (which may show people and carry GPS), and IP
addresses in the audit log. Retention: the address of an invitation nobody accepted 90 days after it
ended, when a nightly job erases it (**D76**; audit entries never hold it, FR-047), exports 30 days, soft-deleted uploads 30 days, audit log
retained for the life of the tenant, tenant data deleted on request by Owner or Platform Super
Admin with an audited confirmation.

**The hosting region is settled; the residency approval is not.** The product owner selected
**EU / Frankfurt** as the hosting region (**D30**, confirmed 2 Dec). That selection records *where*
the platform runs. It is **not** a determination that Saudi PDPL permits it, and **not** an approval
of international personal-data transfers.

**Still open — a gate before any customer data is loaded:** whether Saudi PDPL requires in-Kingdom
residency for pilot customers, and what lawful transfer basis covers EU hosting if it does not.
Supabase offers no Saudi region, so the options are EU hosting with the appropriate transfer basis,
or a self-managed in-Kingdom Postgres — a material change to the plan. Conflict **C9**, action
**A4**, due Thu 17 Dec. No engineering work clears this gate, and selecting the region does not
close it.

## 9. Reviews and verification

Security review is a gate at each phase, not a final step: the RLS coverage report and the
cross-tenant test suite must be green at every gate. Before R1: dependency vulnerability scan
(Python and Node), OWASP ZAP baseline against staging, Supabase security advisors with zero
errors, a secret-scan of the full history, and a restore test from backup.

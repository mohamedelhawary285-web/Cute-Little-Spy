# P0 Design — Auth Configuration and the Frozen Foundation Contract

**Version:** 1.0 · **Date:** 2026-12-02 · **Covers:** WP P0.5, P0.6
**Status:** design only. P0 does not begin until action **A6** is given.
**Normative sources:** constitution §VI, §Development Workflow ·
`../architecture/security.md` §2, §7 · `../architecture/invitations.md` ·
`../architecture/api-contracts.md` · `../architecture/backend.md` §3, §4 ·
`../architecture/infrastructure.md` §1, §4

Companions: `p0-core-schema.md`, `p0-foundation-tables.md`, `p0-monorepo-and-ci.md`.
§9 collects what this design found and what each finding needs.

## 1. Scope

P0.5 configures Supabase Auth and Resend in the **dev** project only, and captures that
configuration as code where the platform allows. P0.6 produces the FastAPI skeleton, the OpenAPI 3.1
document, the frozen foundation surface and the generated TypeScript client. No business endpoint is
implemented in P0: the handlers return `501` behind a complete, typed contract, which is exactly what
Track C needs and nothing more.

## 2. Supabase project configuration (dev)

| Setting | Value | Why |
|---|---|---|
| Public sign-ups | **disabled** | Tenants are created by the platform; everyone else arrives by invitation (`security.md` §2) |
| Anonymous sign-ins | disabled | No path in the product needs them |
| Email confirmation | required | — |
| Password policy | minimum 10 characters, letters and digits required | constitution §VI |
| Leaked-password protection | on | Free, and the pilot's users will reuse passwords |
| Magic-link / OTP lifetime | 3600 s | `security.md` §2 |
| Refresh-token rotation | on, with a short reuse interval | Limits replay of a stolen refresh token |
| JWT signing | **asymmetric** keys; the API verifies against the project JWKS | `security.md` §2; no shared secret in the API |
| Redirect allow-list | `http://localhost:3000/**`, `https://dev.littlecutespy.app/**`, `https://staging.littlecutespy.app/**`, `https://littlecutespy.app/**` | Nothing else may receive a token |
| Site URL | the environment's own host | — |
| MFA | off for R1; the `aal` claim is read and logged, never required | Keeps the upgrade path open without shipping an unused screen |
| SMTP | `smtp.resend.com`, port 465, user `resend`, sender `no-reply@littlecutespy.app` | Resend location 1 of three (`invitations.md` §4) |
| Auth rate limits | email sends per hour and token verifications per IP set to the lowest workable values | Threat T11 |
| **Data API** | **exposed schemas: none** | See below |
| **Sign-in path** | **Password and magic-link sign-in are proxied through the FastAPI API** (`/auth/sign-in`, `/auth/magic-link`, `/auth/password-reset`), not called directly by the browser against Supabase Auth. The proxy consults the failed-attempt counters first, performs the grant server-side with the publishable key, and returns a session for the browser to install. Required for FR-021/021a/021b/021c because Supabase's Password Verification Attempt hook is Teams/Enterprise only (**D48**, proposed). |

**Switch the Data API off.** Decision **D10** says the browser never queries Postgres and Supabase
JS is used only for authentication. With that true, PostgREST serves no purpose in this product, and
leaving it on means every table's RLS is load-bearing against an anonymous internet-facing
endpoint. Setting exposed schemas to none removes the surface instead of defending it, and it pairs
with the privilege baseline in `p0-core-schema.md` §4 that revokes `anon`'s access to `public`.
This is not currently recorded anywhere; see §9.3.

**What is captured as code.** `supabase/config.toml` holds the local-stack equivalent of every row
above, so a laptop behaves like dev. The hosted projects are configured through the dashboard or the
Management API, which `config.toml` does not reach. The P0 deliverable is therefore the table above
as a reviewed checklist, applied to dev and filed with the gate record; a drift check against the
Management API is a P1 candidate, not a P0 one, and is listed as such rather than assumed.

## 3. Email, and what "bilingual" actually means per message

Resend is configured in three places with separate dev and prod keys (`invitations.md` §4). The
product owner enters every key value (action **A5**); the P0 deliverable is the wiring and the
templates.

Supabase Auth allows **one template per email type**, with no per-recipient locale. The split
follows from that, and Gate 0's "in both languages" has to be read accordingly:

| Email | Sent by | Localisation |
|---|---|---|
| Invitation | **API → Resend API** | Fully localised. The locale comes from the invitation, defaulting to `tenants.default_locale` |
| Correction-request and report-ready notices (P2/P3) | API → Resend API | Fully localised from `profiles.locale` |
| Magic link, password reset, email change, confirmation | **Supabase Auth → Resend SMTP** | **One bilingual template**: an English block, then an Arabic block in a `dir="rtl" lang="ar"` container, both carrying the same action link |

A single bilingual template is the honest answer for the auth emails, because at the moment Supabase
sends them the recipient's locale is not known — a password reset is requested by someone who is, by
definition, not signed in. The alternative is to stop using Supabase's mailer for these, generate
links through the admin API and send them ourselves through Resend; that buys true per-locale auth
emails at the cost of owning four more templates and a link-generation path. It is a reasonable P1
or P2 refinement and is recorded as a question in §9.1, not assumed here.

Arabic email rendering gets the same treatment as the app: logical properties, no mirrored layout
left to the client, and both blocks verified in Gmail and Outlook web as part of the Gate 0 email
test.

## 4. The request pipeline, and the error catalogue

`backend.md` §3 fixes the pipeline. P0 implements it end to end with no business logic behind it:

```
request_id → structured log context → rate limit
  → current_user()    verify the JWT against the Supabase JWKS; identity only
  → active_tenant()   read X-Tenant-Id, look up memberships in the DB, check tenant status
  → require_role(...) role gate from the permission matrix
  → require_scope(...) region/store scope for the target entity
  → handler
```

`current_user()` caches the JWKS in process with a short TTL and refuses an unknown `kid` rather
than refetching on demand, so a malformed token cannot drive fetch traffic. `active_tenant()`
returns `TenantContext(tenant_id, role, assignments)` read from the database on every request, with
the ≤ 30 s cache of `multi-tenancy.md` §3 — invalidated on membership, assignment and tenant-status
writes, and bypassed entirely for approval and platform checks. `GET /me` and the health endpoints
are the only routes that do not require `X-Tenant-Id`.

Errors are RFC 9457 `application/problem+json`, with `type` = `/problems/<slug>`, plus `title`,
`status`, `detail`, `instance` (the request id) and, for validation, an `errors` array. The slugs are
part of the frozen contract, because the frontend branches on them:

| Slug | HTTP | Raised when |
|---|---|---|
| `unauthenticated` | 401 | Missing, expired or unverifiable token |
| `tenant_header_missing` | 400 | A tenant route arrived without `X-Tenant-Id`. **Never** resolved to a default tenant |
| `tenant_not_member` | 403 | The caller holds no membership in that tenant |
| `tenant_suspended` | 423 | Membership exists, `tenants.status = 'suspended'` |
| `forbidden` | 403 | Role gate refused |
| `out_of_scope` | 403 | Field Supervisor outside their assigned scope |
| `not_found` | 404 | Unknown id, **and** any id belonging to another tenant — no existence leak |
| `validation_failed` | 422 | Request body or query failed schema validation |
| `conflict` | 409 | Generic uniqueness or state conflict |
| `last_owner_protected` | 409 | From the membership guard (`p0-foundation-tables.md` §3) |
| `invitation_invalid` | 400 | Every invitation failure, with one identical body (threat T11) |
| `rate_limited` | 429 | With `Retry-After` |
| `payload_too_large` | 413 | Body or upload limit |
| `internal_error` | 500 | Never carries a stack trace or a database message |
| `self_approval_forbidden`, `invalid_transition` | 409 | **Reserved in P0**, implemented in P2 |

**D53 (proposed): six more slugs join the frozen catalogue before Gate 0.** The fourteen active
slugs above are unchanged. These six are new — none appears in this document's original catalogue — and they come
from the region, assignment and sign-in surfaces that spec `001` designs:

| Type | HTTP | Notes |
|---|---|---|
| `region_hierarchy_invalid` | 422 | Carries a `reason` of `cycle`, `depth` or `cross_tenant`. Maps `P0006`, `P0007` and a composite-FK violation onto one slug the client can branch on |
| `region_in_use` | 409 | A region with children or live assignments cannot be deleted |
| `assignment_target_not_yet_supported` | 422 | Store-level scope, accepted in shape and refused in behaviour until P2 (**D40**). Names the phase that will support it |
| `assignment_role_invalid` | 422 | An assignment may only be given to a Field Supervisor (`P0008`) |
| `platform_admin_conflict` | 409 | The membership/platform-admin mutual exclusion (`P0005`, **D51**) |
| `redirect_not_allowed` | 400 | A `redirect_to` outside the allow-list, refused by the proxy of **D48** before any token is issued |

Twenty-two types in all: these six, the fourteen above, and the two P2 slugs reserved below —
**twenty** of them active in P0, which is the number the API's problem catalogue implements.

Reserving the two P2 slugs now costs nothing and means the client's error handling does not change
shape when the review lifecycle lands.

## 5. OpenAPI: structure, stability and the freeze

The document is generated by FastAPI (OpenAPI 3.1), served at `/openapi.json`, and is the source of
truth for both the generated client and the frontend's zod schemas.

**Stability tagging.** Each operation declares its contract status explicitly:

```python
def contract(status: Literal["stable", "draft"]) -> dict:
    return {"openapi_extra": {"x-contract-status": status}}

@router.get("/members", response_model=Page[Member], **contract("stable"))
async def list_members(...): ...
```

A unit test asserts that **every** route carries the extension, so a new endpoint cannot be silently
untagged, and a second test asserts that the set of `stable` operation ids equals the list committed
in `contracts/stable.txt`. Promoting an endpoint to `stable` is therefore an explicit, reviewable
line in a diff — which is what makes "an endpoint becomes `stable` only once its tables and RLS
exist" enforceable rather than aspirational.

**The freeze.** `contracts/openapi.foundation.json` is the Gate 0 artifact. CI diffs the generated
document against it and fails on any change to a `stable` operation unless the snapshot and
`contracts/CHANGELOG.md` are updated in the same pull request (`p0-monorepo-and-ci.md` §8).

**The mock.** Track C runs a Prism mock against the frozen snapshot from day two, so the design
system and app shell are built against the real contract and never against a hand-written stub that
can drift.

Conventions baked into the skeleton, all of them frozen at Gate 0:

| Concern | Decision |
|---|---|
| Field naming | `snake_case` in JSON, matching the database, so no translation layer exists to disagree with itself |
| Time | ISO-8601 with an explicit `Z`; the database stores UTC |
| Money | A decimal **string** plus a sibling `currency`, never a JSON number — `numeric(14,2)` does not survive a float round-trip (`backend.md` §4) |
| Pagination | `{"items": [...], "next_cursor": "…"}`; `limit` ≤ 200, default 50; the cursor is an opaque base64 of (sort key, id) |
| Headers | `X-Tenant-Id` required on every tenant route; `X-Request-Id` accepted and echoed; `Idempotency-Key` where §9.4 applies |
| Localisation | `Accept-Language` chooses message and email language; it is never an authorization input |
| Enums | Wire values are the database enum values verbatim, so there is one vocabulary end to end |

## 6. The frozen foundation surface

These operations are `stable` at Gate 0. Every one of them is backed by a table that exists after
migration 12, which is the precondition the constitution sets for freezing.

| Operations | Notes |
|---|---|
| `GET /healthz`, `GET /readyz` | No auth; `readyz` checks the database and, from P2, the queue |
| `GET /me`, `PATCH /me` | The only tenant-free authenticated routes. `/me` lists memberships **with tenant status**, so the client can render the suspended message |
| `GET /tenant`, `PATCH /tenant` | Settings. `status` and `slug` are read-only here by design |
| `GET /members`, `PATCH /members/{user_id}`, `DELETE /members/{user_id}` | `PATCH` and `DELETE` surface `last_owner_protected` |
| `POST /members/transfer-ownership` | Owner only |
| `GET /invitations`, `POST /invitations`, `POST /invitations/{id}/resend`, `DELETE /invitations/{id}` | `DELETE` is a revocation (an `UPDATE`), not a row deletion |
| `POST /invitations/accept` | Two-step for a new user; see §9.2 |
| `GET /regions`, `POST /regions`, `PATCH /regions/{id}`, `DELETE /regions/{id}` | Region tree; `DELETE` refuses a region with children or assignments |
| `GET /assignments`, `POST /assignments`, `DELETE /assignments/{id}` | **`scope_type: "location"` returns `422` until P2** (`p0-foundation-tables.md` §9.5). The contract is final; the behaviour is documented and tested |
| `GET /audit-log`, `?format=csv` | Admin and Owner, their own tenant only |

Left `draft` at Gate 0, deliberately: `GET /fx-rates` and `PUT /fx-rates` (the table is P2 —
`p0-foundation-tables.md` §9.8), and every `/platform/*` route, whose service-role path and audit
requirements are P3 work and should not be frozen from a skeleton.

## 7. The generated client

`packages/api-client` is generated by a pinned generator from the OpenAPI document into three
artifacts: request/response **types**, a thin typed **fetch client**, and **zod schemas** for
`react-hook-form` (`frontend.md` §1). The output is committed and drift-checked in CI
(`client-drift`), so a contract change that nobody regenerated fails the build rather than the
runtime. The file header marks it generated; `.eslintignore` and the review checklist both treat it
as read-only.

`apps/web/src/lib/api/` wraps the generated client with exactly three concerns: attaching the
access token, attaching `X-Tenant-Id`, and turning a `problem+json` body into a typed error the UI
can branch on. Nothing else about the transport is allowed to spread into components.

## 8. Tests for P0.6

| Test | Asserts |
|---|---|
| Contract snapshot | the generated document equals `contracts/openapi.foundation.json` |
| Tagging | every route has `x-contract-status`; the `stable` set equals `contracts/stable.txt` |
| Problem shape | every error response in the document uses the problem schema, and every slug in §4 appears in it |
| Schemathesis smoke | no 5xx, and responses match the schema, over the implemented endpoints |
| Pipeline (pytest) | missing `X-Tenant-Id` → 400; a tenant the caller does not belong to → 403; a suspended tenant → 423; an unknown or other-tenant id → 404; an expired token → 401 |
| Client drift | regenerating the client produces no diff |

The pipeline row is the one that matters most at Gate 0: it is the first mechanical proof that
`multi-tenancy.md` §2's rule — a missing or unknown tenant header is an error and never resolves to
a default — is actually true in code, before any endpoint exists that could leak because of it.

## 9. Findings

1. **Per-locale auth emails are not possible through Supabase's mailer.** One template per type, and
   at send time the recipient's locale is unknown. P0 ships one bilingual template per auth email
   and fully localised API-owned emails (§3). Gate 0's "received in both languages" should be read
   as "the invitation arrives in the recipient's language; the magic-link and reset emails arrive
   bilingual". Worth one line in `roadmap.md` §3's Gate 0 criteria, and an open question about
   whether to take auth emails over to the Resend API in P1.
2. **The new-user branch of invitation acceptance cannot create the membership in the same call.**
   `invitations.md` §2 has acceptance insert `memberships` "in one transaction", and §3 confines the
   service role to creating the auth user. For someone with no account there is no session at that
   moment, so `auth.uid()` is null and the membership cannot be created as the caller — the only
   ways out are to widen the service-role exception or to split the call. The design keeps **D21**
   exactly as written and splits it:
   - **Call 1** (no session): validate the token, create the auth user through the service role,
     send the Supabase recovery link with `redirect_to` set to
     `/{locale}/invite/accept?token=<raw>`. The invitation stays live — `accepted_at` is **not** set.
   - **Call 2** (signed in, same token): `app.accept_invitation()` runs and the membership,
     assignments, `accepted_at` and audit row all land in one transaction.

   The raw token travels in a link the recipient already holds by email, so nothing new is exposed,
   and it is still never logged. `invitations.md` §2 needs this split spelled out, along with the
   consequence that an abandoned call 1 leaves an auth user with no membership — harmless, since
   such a user can sign in and see nothing, but it should be a documented state rather than a
   surprise in the members list.
3. **Disabling the Data API is not recorded anywhere.** It follows from D10 and materially reduces
   the attack surface, but `infrastructure.md` and `security.md` are silent on it. It deserves a row
   in `infrastructure.md` §1 and a line in `security.md` §7, or a short decision record, because
   turning it back on later would quietly re-expose every table.
4. **`Idempotency-Key` has no storage anywhere in the schema.** `backend.md` §4 requires it on
   invitation accept, uploads-complete, export create and AI chat send, and replay protection needs
   a table of key → request hash → stored response. There is none in `database.md`. For P0 this
   costs nothing: acceptance is already idempotent by construction — the row lock plus `accepted_at`
   plus the unique `(tenant_id, user_id)` membership key make a double submit safe, which is what
   the pgTAP concurrency test proves. The header is accepted and ignored in P0. An
   `idempotency_keys` table should be added in P2 with uploads-complete, where a replay genuinely
   duplicates work, and `database.md` §7 should list it.
5. **`/platform/*` should not be frozen at Gate 0.** `api-contracts.md` marks all of it `S`, but
   those routes use the service role and need an audit entry per call, and none of that exists until
   P3.4. Freezing a skeleton would mean either breaking the freeze later or shipping a contract
   nobody validated. Keep them `draft` until P3, and amend the markers in `api-contracts.md`.

## 10. Disposition of the findings in §9

Closed by the consistency pass of 2 December (plan v2.3.1, open-items v1.2).

| # | Finding | Status | Where it now lives |
|---|---|---|---|
| 9.1 | Per-locale auth emails are impossible through Supabase's mailer; one bilingual template per auth email | **Closed** | `../architecture/invitations.md` §4 carries the per-sender localisation table · `../roadmap.md` §3 already words the Gate 0 criterion correctly ("a test invite in the recipient's language, and magic-link and password-reset emails as the bilingual template") · registry **D42**, **approved 2026-12-02 (A18)**. The open question of moving auth email to the Resend API is recorded as a P1/P2 refinement, not a P0 item |
| 9.2 | The new-user branch of acceptance cannot create the membership in the same call | **Closed** | `../architecture/invitations.md` §2 (the two-call split, including the abandoned-call-1 state) and §3 (the security-definer path, correcting "runs as the caller through normal RLS") · registry **D39** |
| 9.3 | Disabling the Data API is recorded nowhere | **Closed** | `../architecture/infrastructure.md` §1 (a row per environment plus the reasoning) · `../architecture/security.md` §1 threat **T1b** and §7 · registry **D41**, **approved 2026-12-02 (A18)** |
| 9.4 | `Idempotency-Key` has no storage anywhere in the schema | **Closed** | `../architecture/database.md` §7 adds `idempotency_keys` as a **P2** table · `../architecture/backend.md` §4 states that P0/P1 accept and ignore the header, why that is safe, and when it stops being safe |
| 9.5 | `/platform/*` should not be frozen at Gate 0 | **Closed** | `../architecture/api-contracts.md` §Platform administration — every route now `D` until P3, with the platform-versus-tenant AI control split stated alongside |

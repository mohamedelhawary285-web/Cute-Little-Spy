# API Contracts

**Version:** 1.1 · **Date:** 2026-12-02 · OpenAPI 3.1 at `/openapi.json`.
`S` = contract frozen (`x-contract-status: stable`) and safe for frontend integration ·
`D` = draft, may change.
All tenant routes require `Authorization: Bearer <jwt>` and `X-Tenant-Id`.
Min role uses the matrix in `roles-and-permissions.md` §2.

**An endpoint may only be `S` once its tables and RLS exist** (constitution §Development Workflow).
CI enforces it: every operation must carry `x-contract-status`, the set of `stable` operation ids
must equal `contracts/stable.txt`, and any change to a `stable` operation fails the build unless
`contracts/openapi.foundation.json` and `contracts/CHANGELOG.md` are updated in the same pull
request (`design/p0-monorepo-and-ci.md` §8).

**v1.1 (2 Dec)** corrects three marker errors the P0 design found. Each was an endpoint marked
frozen whose table does not exist until P2 or whose implementation does not exist until P3 —
freezing any of them at Gate 0 would mean either breaking the freeze later or shipping a contract
nobody validated:

| Endpoint | Was | Now | Why |
|---|---|---|---|
| `GET /fx-rates` · `PUT /fx-rates` | `S`, in the identity block | **`D`**, moved to the market-data block | `fx_rates` is a **P2.1** table (`design/p0-foundation-tables.md` §9.8) |
| all `/platform/*` | `S` | **`D` until P3** | Service-role path and per-call audit are **P3.4** work (`design/p0-auth-and-contract.md` §9.5) |
| `POST /invitations/accept` | "no session required" | **`S`, two-step for a person with no account** | **D39**; see `invitations.md` §2 |

## Identity, tenancy, members

| Method & path | Purpose | Min role | |
|---|---|---|---|
| `GET /me` | profile + memberships (tenant, role) | any | S |
| `PATCH /me` | name, locale, **theme preference (D47)**, last tenant | any | S |
| `GET /tenant` · `PATCH /tenant` | settings: currency, locale, AI toggles, auto-approve, approved-edit policy | Viewer R / Admin U | S |
| `GET /members` · `PATCH /members/{user_id}` · `DELETE /members/{user_id}` | list, re-role, remove | Analyst R / Admin U D | S |
| `POST /members/transfer-ownership` | transfer | Owner | S |
| `GET /invitations` · `POST /invitations` · `POST /invitations/{id}/resend` · `DELETE /invitations/{id}` | manage | Admin | S |
| `POST /invitations/accept` | accept token. **Two calls for a person with no account** (D39): call 1 without a session creates the auth user and sends the set-password link, leaving the invitation live; call 2, signed in with the same token, creates the membership. One call for an existing auth user, who must be signed in as the invited address | — | S |
| `GET /regions` · `POST /regions` · `PATCH /regions/{id}` · `DELETE /regions/{id}` | region tree | Analyst R / Admin C U D | S |
| `GET /assignments` · `POST /assignments` · `DELETE /assignments/{id}` | Field Supervisor scope. **`scope_type: "location"` returns 422 until P2.3** (D40) — the contract is final, the behaviour is documented and tested | Admin | S |
| `GET /audit-log` (`?format=csv`) | tenant audit | Admin | S |

## Companies and market data

| Method & path | Purpose | Min role | |
|---|---|---|---|
| `GET /companies` · `POST /companies` · `PATCH /companies/{id}` · `POST /companies/{id}/archive` | competitor registry | Viewer R / Analyst C U | S |
| `GET /companies/own` · `PUT /companies/own` | our company profile | Viewer R / Analyst U | S |
| `GET /companies/{id}/{dimension}` · `POST` · `PATCH /{record_id}` · `DELETE /{record_id}` | records for `products`, `product-features`, `prices`, `promotions`, `market-shares`, `revenues`, `sales-estimates`, `campaigns`, `messaging`, `reviews`, `headcounts`, `locations`, `store-images` | Viewer R (approved only) / Analyst C U D | S |
| `GET /companies/{id}/{dimension}/{record_id}/history` | change history | Analyst | D |
| `GET /features` · `POST /features` · `POST /features/merge` | feature dictionary | Analyst | S |
| `GET /fx-rates` · `PUT /fx-rates` | FX rates. **Draft until P2.3**: the `fx_rates` table is created in P2.1, so this cannot be frozen at Gate 0 | Viewer R / Admin U | **D** |

## Field operations

| Method & path | Purpose | Min role | |
|---|---|---|---|
| `GET /field/scope` | regions and stores visible to the caller | Field Supervisor | S |
| `GET /field/visits` · `POST /field/visits` · `PATCH /field/visits/{id}` | store visits (scope-checked) | Field Supervisor C in scope / Analyst all | S |
| `POST /field/visits/{id}/submit` | submit visit and its observations | Field Supervisor, Analyst | S |
| `GET /field/visits/{id}/observations` · `POST` · `PATCH /{obs_id}` | observations; `PATCH` only while `draft` | Field Supervisor own drafts | S |
| `POST /field/observations/{id}/photos` | signed upload URL | Field Supervisor in scope | S |
| `GET /corrections` · `POST /corrections` · `POST /corrections/{id}/resolve` | correction requests | Field Supervisor C in scope / Analyst all | S |

## Review and approval

| Method & path | Purpose | Min role | |
|---|---|---|---|
| `GET /review` | queue: filters by dimension, source, confidence, store, submitter | Analyst | S |
| `POST /review/{entity_type}/{id}/claim` | → `under_review` | Analyst | S |
| `POST /review/{entity_type}/{id}/approve` | → `approved`; 409 `self_approval_forbidden` | Analyst | S |
| `POST /review/{entity_type}/{id}/reject` | reason required | Analyst | S |
| `POST /review/{entity_type}/{id}/request-correction` | note required | Field Supervisor in scope, Analyst | S |
| `POST /review/{entity_type}/{id}/resubmit` | → `resubmitted` | submitter, Analyst | S |
| `POST /review/bulk-approve` | ids or "AI ≥ threshold for upload X"; never field submissions | Analyst | D |

## Uploads and ingestion

| Method & path | Purpose | Min role | |
|---|---|---|---|
| `POST /uploads` | signed upload URL after name/type/size validation | Field Supervisor (scoped), Analyst | S |
| `POST /uploads/{id}/complete` | magic-byte check, dedupe by sha256, enqueue | as above | S |
| `GET /uploads` · `GET /uploads/{id}` · `GET /uploads/{id}/download` | list, status, signed download | Viewer R | S |
| `GET /uploads/{id}/preview` · `POST /uploads/{id}/mapping` | spreadsheet preview and column mapping; import writes `submitted` | Analyst | S |
| `POST /uploads/{id}/retry` · `DELETE /uploads/{id}` | retry, delete (optionally derived records) | Analyst | S |
| `GET /mapping-templates` · `POST` · `DELETE /{id}` | templates | Analyst | S |

## Research projects

| Method & path | Purpose | Min role | |
|---|---|---|---|
| `GET /projects` · `POST /projects` · `PATCH /projects/{id}` · `POST /projects/{id}/archive` | projects | Viewer R / Analyst C U | S |
| `GET /projects/{id}/companies` · `POST` · `DELETE /{company_id}` | companies in scope of the project | Analyst | S |
| `GET /projects/{id}/members` · `POST` · `DELETE /{user_id}` | project membership (visibility only, never widens access) | Admin | D |
| `GET /projects/{id}/contents` | uploads, visits, analyses, conversations, reports attached | Viewer | D |

## Analysis, AI and reports

| Method & path | Purpose | Min role | |
|---|---|---|---|
| `GET /analysis/comparison` | unified market comparison: features, price index, share, presence | Viewer | S |
| `GET /analysis/dashboard/executive` | KPI set for the executive view | Viewer | S |
| `GET /analysis/price-positioning` · `/market-share` · `/trends` · `/locations` | analytical views | Viewer | S |
| `GET /analysis/positioning-map` · `/gaps` | deferred by D15; contract reserved | Viewer | D |
| `POST /insights/swot` · `POST /insights/recommendations` · `GET`/`PATCH /insights/{id}` | AI insights with citations, editable | Analyst | D |
| `GET /ai/conversations` · `POST /ai/conversations` · `GET /ai/conversations/{id}` · `DELETE /{id}` | AI chat history | Analyst, Viewer (own) | S |
| `POST /ai/conversations/{id}/messages` | ask a question; streams; returns citations | Analyst, Viewer | S |
| `GET /ai/config` (tenant) · `PATCH /ai/config` | external-processing toggle, provider preference, token cap | Admin | S |
| `GET /reports` · `POST /reports` · `PATCH /reports/{id}` · `DELETE /{id}` | saved report definitions | Analyst | S |
| `POST /exports` · `GET /exports` · `GET /exports/{id}/download` | PDF/CSV/XLSX generation and download | Viewer | S |
| `GET /{any-list}?format=csv\|xlsx` | tabular export of any list endpoint | Viewer | S |
| `GET /report-schedules` … | **deferred to R2**; not in R1 OpenAPI | — | — |

## Platform administration

| Method & path | Purpose | |
|---|---|---|
**All `/platform/*` routes stay `D` (draft) until P3.** Their service-role path and their per-call
audit requirement are P3.4 work; freezing a skeleton at Gate 0 would mean either breaking the freeze
later or shipping a contract nobody validated (`design/p0-auth-and-contract.md` §9.5).

| Method & path | Purpose | |
|---|---|---|
| `GET /platform/tenants` · `POST /platform/tenants` · `POST /platform/tenants/{id}/suspend` · `/reactivate` · `DELETE /platform/tenants/{id}/data` | tenant lifecycle; create invites the first Owner | **D** |
| `GET /platform/users` · `POST /platform/users/{id}/disable` · `POST /platform/users/{id}/resend-invite` | users across tenants | **D** |
| `GET /platform/usage` | monthly usage and AI cost per tenant | **D** |
| `GET /platform/jobs` · `POST /platform/jobs/{id}/retry` | failed jobs | **D** |
| `GET /platform/ai-config` · `PUT /platform/ai-config` | **the only place provider credentials, per-purpose provider/model selection, fallback order and ceilings are controlled.** Platform Super Admin only | **D** |

All `/platform/*` routes require a `platform_admins` row, use the service role, and write a
**`platform_audit_log`** entry per call — or `audit_log` where the action is scoped to one tenant
(**D37**). They expose tenant **metadata**, not business data.

**Platform AI configuration versus tenant AI configuration.** These are different surfaces and must
not be conflated:

| | `PUT /platform/ai-config` | `PATCH /ai/config` |
|---|---|---|
| Who | **Platform Super Admin only** | tenant Company Admin / Owner |
| Controls | provider credentials, which providers are enabled platform-wide, per-purpose model and routing, fallback order, token and cost ceilings, the default tenant policy | the tenant's external-processing toggle, a *preference* among **already-enabled** providers, and the tenant's own monthly token cap |
| Never | — | **never reads, sets or rotates a provider credential**, and never enables a provider the platform has disabled. A tenant's bring-your-own key is written to Supabase Vault and referenced by name; no endpoint returns it |

## Health

`GET /healthz` (liveness) · `GET /readyz` (database and queue reachable). No auth.

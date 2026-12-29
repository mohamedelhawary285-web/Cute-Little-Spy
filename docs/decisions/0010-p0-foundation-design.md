# 0010 — The P0 foundation design, and the six corrections it forced

**Status:** **Accepted** · **Date:** 2026-12-02 ·
**Decisions:** D35, D36, D37, D38, D39, D41, D42, D43
**Approved by the product owner on 2026-12-02**: D35 with plan v2.3 (action **A6**), and D41, D42
and D43 as the three operational decisions of action **A18**. Both actions are closed; the evidence
of record is `../open-items.md` §7.1.

| Decision | Status | Closed by |
|---|---|---|
| D36, D37, D38, D39 | **Accepted (forced)** — each is a consequence of a rule constitution §I or §VI already makes non-negotiable, recorded for traceability rather than as a new choice | nothing; they are not choices |
| D35 (this design set is the design of record) | **Accepted** | **A6** — plan v2.3 approved 2 Dec 2026 |
| D41 (Data API disabled), D42 (one bilingual auth template), D43 (`pgtap` in production) | **Accepted** | **A18** — approved 2 Dec 2026 |

An earlier blanket "Proposed" conflicted with `../open-items.md` §1, which recorded D35–D39 as
Accepted. The per-decision split above was the reconciliation; with A6 and A18 given, every row of
it now reads Accepted, by two different routes that are kept distinct on purpose — four forced
consequences, and four approved choices.

## Context

Plan v2.2 specified P0 as eight work packages. Turning those into an implementation design —
migration order, DDL, policies, helper bodies, the request pipeline, the contract freeze — surfaced
places where the architecture documents, read literally, cannot all be true at once. Each one is a
small contradiction with a forced resolution, not a reopened decision.

1. `database.md` §1 gives `memberships.role` a "6-value enum", while
   `roles-and-permissions.md` §1 and `multi-tenancy.md` §6 make Platform Super Admin a row in
   `platform_admins` and explicitly not a tenant member. A sixth value could never legally appear.
2. `database.md` §1 gives `audit_log` no `tenant_id`, `security.md` §6 says entries carry a tenant,
   and some audited platform actions — disabling a user, changing AI configuration — have no
   tenant at all. Constitution Principle I forbids a nullable `tenant_id` on a tenant-owned table.
3. `multi-tenancy.md` §4's `app.is_member()` folds in `tenants.status = 'active'`. With only that
   helper, a member of a suspended tenant cannot read `tenants.status`, so the API cannot tell 403
   from 423 — and FB-001 requires a clear suspension message.
4. `invitations.md` §3 has membership creation "run as the caller through normal RLS", but a person
   accepting an invitation is not yet a member and satisfies no insert policy. For someone with no
   account there is not even a session.
5. A Supabase project grants every newly created table to `anon` by default, so
   `multi-tenancy.md` §7's "`anon` has no grants" test would fail on day one unless the default
   privileges are revoked first.
6. Supabase Auth allows one email template per type, with no per-recipient locale, so "bilingual
   emails" cannot mean the same thing for an invitation we send and a password reset Supabase sends.

## Decision

**D35.** The four documents in `docs/design/` are the design of record for P0: monorepo and CI,
schema foundations and authorization primitives, the foundation tables with their policies and the
pgTAP suite, and auth configuration with the frozen contract. They include three CI guards that
make conventions mechanical — a migration hash manifest for forward-only, an OpenAPI snapshot diff
keyed on `x-contract-status`, and generated `docs/database/` that fails the build when schema and
documentation disagree.

**D36.** `app.member_role` has five values. Platform Super Admin is a `platform_admins` row.

**D37.** Audit is two tables: `audit_log` with `tenant_id NOT NULL`, and `platform_audit_log` for
actions with no tenant. Both append-only by grant, by policy and by trigger.

**D38.** `app.has_membership(tenant)` is added beside `app.is_member(tenant)`. Data policies use
`is_member`; only the `tenants` and `memberships` rows use `has_membership`.

**D39.** Invitation acceptance by a person with no account is two calls — create the auth user and
send the link, then complete acceptance once signed in with the same token. D21's service-role
exception is not widened, and `app.accept_invitation()` is a security-definer function the caller
invokes, so the membership insert never needs a service-role write.
*Replaced by **D80** (product owner, 29 Dec 2026): one call and no second email. The membership is
still created by `app.accept_invitation()` as the signed-in person, never by the service role.*

**D41** (approved, A18, 2 Dec 2026). The Supabase Data API is disabled in all three projects and
`anon` holds no privileges in `public`. This follows from D10: the browser never queries Postgres,
so PostgREST serves no purpose and should not be an internet-facing surface defended only by RLS.

**D42** (approved, A18, 2 Dec 2026). Supabase-sent auth email uses one bilingual template;
API-owned email is localised per recipient. Moving auth email to the Resend API for true per-locale
sending is a candidate for P1, not a P0 commitment.

**D43** (approved, A18, 2 Dec 2026). `pgtap` is installed by migration in every environment, so
production's schema is the one CI proved. The product owner approved the plain form, with no
production-only drop migration.

## Consequences

- `database.md`, `multi-tenancy.md`, `invitations.md`, `security.md` and `api-contracts.md` each
  need a one-line correction; the list is in `design/p0-foundation-tables.md` §9 and
  `design/p0-auth-and-contract.md` §9.
- Two work packages are added to P0: creating `api_user` (P0.9) and the first platform admin
  (P0.10). Both need a password or a real user id, so neither can live in a migration.
- `/fx-rates` and all of `/platform/*` stay `draft` at Gate 0; their tables and audited service-role
  path do not exist until P2 and P3.
- `Idempotency-Key` is accepted and ignored until P2, when an `idempotency_keys` table ships with
  uploads-complete. Invitation acceptance is already idempotent by row lock and unique key.
- A separate consequence large enough for its own entry: store-level assignment scope cannot exist
  in P1. That is D40 and conflict C10, not this ADR.
- D41, D42 and D43 were action **A18**, approved on 2 December 2026, so P0.3a, P0.5a and P0.5c
  carry no open decision. The Gate 0 criteria that depended on them are cleared.

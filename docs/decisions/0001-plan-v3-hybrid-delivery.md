# 0001 — Plan v3: hybrid delivery and data-access rules

**Status:** Accepted · **Date:** 2026-11-30 · **Constitution:** 1.1.0 → 1.2.0

## Context

Review of implementation plan v2.0 found: strictly sequential Database → Backend → Frontend
phases delayed all user feedback to January and made database- and API-only specs unable to meet
the constitution's Definition of Done; Supabase invite links cannot last the required 7 days and
fail for existing users; JWT membership claims go stale for up to an hour; the API's database
connection implied `postgres` credentials; prod was deployed after the pilot was due to start on
it. The team is one full-time product owner driving Claude Code, and the Jan 29 launch is fixed.

## Decision

- Hybrid delivery: `001-foundation`, then end-to-end feature specs (D12).
- API connects as least-privilege `api_user` that can only assume `authenticated` (D18).
- Membership/role read from the database on every request; JWT hook dropped (D19).
- Own invitation tokens sent via the Resend API; the API uses the service role only to create the
  invited auth user on acceptance (D20, D21).
- Every AI record starts as `pending_review`; per-tenant opt-in auto-approve (D14).
- Prod readiness and platform admin before the Jan 12 pilot (D17); scope trimmed (D15).

Full list: `docs/implementation-plan.md` §0.2 and §12.

## Consequences

- Constitution 1.2.0: Principle I gains the invitation service-role exception, the `api_user`
  rule and the database-as-source-of-truth rule; the workflow and DoD apply per feature spec.
- Deferred: positioning map, gap list, monthly usage page, history viewer, ownership transfer.

# 0006 — The API owns invitations; `inviteUserByEmail` is not used

**Status:** **Accepted** · **Date:** 2026-12-02 · **Decisions:** D20, D21, D28, D39
**Approved by the product owner on 2026-12-02** as part of plan v2.3 (action **A6**).

## Context

Two mechanisms were described in different documents: Supabase Admin API `inviteUserByEmail`
(FB-001, plan v2.1) and the API sending invitation emails through Resend (ADR 0001, D20). Leaving
both in the plan guarantees that two half-implementations appear.

Supabase's invite link cannot meet the 7-day validity the requirements state, carries no role or
assignment payload, and fails outright for a person who already has an account in another tenant —
which is the normal case in a multi-tenant product.

## Decision

The API owns the invitation. It generates a 32-byte CSPRNG token, stores only its SHA-256 hash
with a 7-day expiry, the invited role and any pending assignments, and emails the link through the
**Resend API**. `inviteUserByEmail` is not used anywhere.

Acceptance validates the hash, expiry, revocation and supersession, returning one generic error for
every failure so tokens cannot be probed. If the auth user already exists, the caller must be
signed in as that person. If not, the API uses the **service role for exactly one purpose** —
creating the auth user — then Supabase's own recovery email lets the person set a password. The API
never handles passwords. Membership and assignments are created in one transaction with the row
locked, so a double-submit cannot produce two memberships.

*Changed by **D80** (product owner, 29 Dec 2026): a new person chooses the password on the invitation
page, and no recovery email is sent. The API passes that password on to the sign-in service, and
never stores or logs it. The service role still only creates the account.*

Resend is configured in three places with separate dev and prod keys: Supabase SMTP (for Supabase's
own emails), the FastAPI runtime (for invitations and notifications), and GitHub Actions
environment secrets (to inject the key at deploy). The product owner enters all key values.

## Consequences

- `invitations` gains `pending_assignments`, `superseded_by` and `revoked_at`.
- The raw token exists only in the email; tests assert it never appears in a response, log line or
  audit row.
- FB-001's reference to `inviteUserByEmail` is superseded.

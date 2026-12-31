# Invitation and Membership Activation — Authoritative Workflow

**Version:** 1.3 · **Date:** 2026-12-29 · Decisions: D20, D21, D28, **D42**, **D73**, **D76**, **D80**. ADR 0006.

**v1.3 (29 Dec)** a new person gives a name, the invited address and a password on the invitation page. There is no
second email and no second call (**D80**, which replaces D39).

**v1.2 (27 Dec)** follows what spec 002 built: the secret travels in the URL fragment (**D73**), audit
entries hold no address, accepting saves the name and the regions, and unused addresses are erased
after 90 days (**D76**).

**v1.1 (2 Dec)** spells out the two-call acceptance split for a person with no account (**D39**)
and corrects §3's claim that membership creation runs as the caller through normal RLS.
This document resolves the ambiguity between Supabase `inviteUserByEmail` and the API sending
invitations through Resend. **The API owns invitations. `inviteUserByEmail` is not used.**

## 1. Why not Supabase `inviteUserByEmail`

| Requirement | `inviteUserByEmail` | API-owned tokens |
|---|---|---|
| Invitation valid for 7 days (FB-001) | Supabase action links expire far sooner and the lifetime is not independently configurable | `expires_at` is ours |
| Invite a person who already has an account in another tenant | Fails — the auth user already exists | Works: the token adds a membership |
| Invite carries a role and pending region/store assignments | No payload | Stored on the `invitations` row |
| Resend, revoke, supersede with audit | Limited | Explicit columns and audit entries |
| Bilingual template under our control | Supabase template | Our own Resend template |

## 2. The workflow

**Create.** `POST /invitations` (Company Admin, Owner, or Platform Super Admin for a first Owner):

1. Validate the email, role and any `pending_assignments`. Reject when an active membership or a
   live pending invitation already exists for that email in the tenant.
2. Generate 32 bytes from a CSPRNG, encode as URL-safe base64 — this is the only time the raw
   token exists. Store **only** `token_hash = sha256(token)`; the column is never selectable by
   the API's read endpoints.
3. Insert `invitations` with `expires_at = now() + 7 days`, `invited_by`, role, assignments.
4. Send the email through the **Resend API** from the FastAPI runtime, bilingual, with the link
   `https://littlecutespy.app/{locale}/invite/accept#token=<raw>`. A fragment is never sent to a
   server, so the token reaches no access log and no referrer (D73). The page hands it to the web
   server once, which keeps it in the protected `invite` cookie for at most 24 hours, and removes it
   from the address bar. The raw token is never logged, never returned in the API response, and
   never written to the audit log.
5. Audit `invitation.created` with the invitation id and role: neither the token nor the address. No
   invitation entry in any audit log holds an address.

**Accept.** `POST /invitations/accept` is callable without a session, with
`{ token, full_name?, email?, password? }`:

1. Hash the token and look it up. Reject when not found, `accepted_at` set, `revoked_at` set,
   `superseded_by` set, or `expires_at` passed. All failures return the same generic error, so the
   endpoint cannot be used to probe which tokens exist.
2. Branch on the email:

   - **An account exists** → the caller must be signed in as that person. If not, the answer is
     `sign_in_required`, whatever was sent with it, and the page returns to the invitation after
     sign-in. No membership is created for a different signed-in user, even if they hold the token.
     This also holds for an account that nobody has signed in to yet: **an invitation never sets or
     changes the password of an account that exists.** Such a person uses "Forgot your password?".
   - **No account, no password sent** → `account_required`, and nothing changes. The page asks this as
     soon as the link is opened, so that it can show the right form.
   - **No account, with `email`, `password` and `full_name`** (**D80**) → the typed address
     must be the invited one, or the answer is `422 invitation_email_mismatch`, which names no address
     and counts as a failed attempt. Then one call does everything:
     1. record the attempt and commit it (`app.record_invited_account`);
     2. create the account with the **service role** and the password the person chose (D21), then
        record the result;
     3. sign in with that password and the publishable key, as any person does;
     4. run step 3 below as that signed-in person, and answer with the session.

     The API passes the password on and never stores or logs it. The sign-in service applies its own
     rule and its check for leaked passwords (`422 password_refused`, FR-017a).

   If the call stops after the account was made, the account has the password its person chose: they
   sign in and accept. An account that never joins is erased with its invitation (**Erase**, below),
   and the platform user list must not present it as an error.

3. In one transaction, through `app.accept_invitation(token_hash, full_name)`: insert `memberships`
   with the invited role, save the name of a person who has none (`422 name_required` asks for it,
   and only once the invitation is known to work; an existing name never changes), insert
   `user_assignments` for the planned regions that still exist and count the others in
   `skipped_regions`, set `accepted_at`, write the audit row.
4. Rate-limit by visitor address: 20 links that cannot be used in an hour; lock the row with `FOR UPDATE` so a double-submit cannot
   create two memberships. Every failure — unknown, expired, revoked, superseded, already accepted,
   wrong email — raises the **same** error, so the endpoint cannot be used to probe which tokens
   exist (threat T11).

**Resend.** `POST /invitations/{id}/resend` issues a new token, sets `superseded_by` on the old
row, and sends a new email. The previous link stops working immediately.

**Revoke.** `DELETE /invitations/{id}` sets `revoked_at`. Audited.

**Expire.** A `pg_cron` job marks passed invitations expired nightly; expiry is also enforced at
acceptance time, so the job is housekeeping rather than a control.

**Erase.** The same job, `app.erase_stale_invitations()`, replaces the address of an invitation that
ended without being accepted 90 days ago (D76). It then deletes the sign-in account that was created
for it, or erases it through `app.erase_person` when it has history. An account stays when its person
joined any team, runs the platform, or is named by an invitation that still holds the address.
Accepting removes the `created_by` mark from the account, so joining counts even after the team is
deleted.

## 3. Service-role boundary

Creating the invited auth user is the **only** service-role operation in the invitation flow, and
one of a small number in the whole system (constitution Principle I). It is wrapped in a single
function, takes the invited address and the password its person chose, can only create, and writes an
audit entry on every call.

**Membership creation does not use the service role, and it cannot run under the caller's own RLS
either.** An accepting user is not yet a member, so they satisfy no `INSERT` policy on
`memberships` — and `INSERT` on `memberships` is denied to `authenticated` outright. Membership is
therefore created by **`app.accept_invitation(token_hash, full_name)`**, a security-definer function that the
caller invokes: the caller's identity is `auth.uid()` inside it, the service role is never involved,
and the token check, the membership, the pending assignments, `accepted_at` and the audit row all
land in one transaction. This corrects the earlier wording "membership creation itself runs as the
caller through normal RLS", which was not implementable (D39,
`design/p0-foundation-tables.md` §9.4).

## 4. Where Resend is configured

Three places, by design, with **separate development and production API keys**. No key is ever
committed, printed, or requested in chat.

| # | Location | Used for | Secret name |
|---|---|---|---|
| 1 | Supabase project → Authentication → SMTP | Supabase's own emails: password reset, magic link, email change | SMTP password field, entered by the product owner in each project |
| 2 | FastAPI runtime environment (Bunny Magic Containers env vars) | Invitation emails, correction-request notices, report-ready notices | `RESEND_API_KEY` |
| 3 | GitHub Actions repository secrets (environment-scoped: `development`, `production`) | Passing the key to the deployment workflow, which injects it into the container environment | `RESEND_API_KEY_DEV`, `RESEND_API_KEY_PROD` |

**What "bilingual" means differs by sender, and the difference is forced by Supabase (D42).**
Supabase Auth allows **one template per email type** with no per-recipient locale, and at the moment
it sends a magic link or a password reset the recipient is by definition not signed in, so their
locale is unknown:

| Email | Sent by | Localisation |
|---|---|---|
| Invitation | **API → Resend API** | **Fully localised** per recipient, from the invitation's locale, defaulting to `tenants.default_locale` |
| Correction-request and report-ready notices (P2/P3) | API → Resend API | Fully localised from `profiles.locale` |
| Magic link, password reset, email change, confirmation | **Supabase Auth → Resend SMTP** | **One bilingual template**: an English block, then an Arabic block in a `dir="rtl" lang="ar"` container, both carrying the same action link |

Gate 0's "a test invite received in the recipient's language, and magic-link and password-reset
emails received as the bilingual template" has to be read exactly that way. Taking auth emails over
to the Resend API — generating links through the admin API and sending them ourselves — would buy
true per-locale auth email at the cost of four more templates and a link-generation path; it is a
P1/P2 refinement, not a P0 one (`design/p0-auth-and-contract.md` §3, §9.1).

All three use the same verified sending domain and sender `no-reply@littlecutespy.app`. A gmail.com
sender is not possible: Resend verifies a domain by DNS records, and a gmail.com `From:` fails
Gmail's own bulk-sender rules and DMARC alignment. Gmail is used for account ownership and test
inboxes only (D22).

Key rotation: generate the new key in Resend, update location 3, redeploy, update location 1, then
revoke the old key. The runbook records this sequence.

## 5. Required tests

- Expired, revoked, superseded, already-accepted and unknown tokens all fail, with an identical
  error body.
- An existing auth user in another tenant can accept and gains a second membership with the right
  role, in **one** call.
- A person with no account completes acceptance in **two** calls; after call 1 the invitation is
  still live (`accepted_at` is null) and no membership exists; after call 2 exactly one membership
  and its assignments exist. An abandoned call 1 leaves a membership-less auth user that can sign
  in and see nothing.
- `INSERT` on `memberships` is denied to `authenticated`, so no path other than
  `app.accept_invitation` can create one.
- A signed-in user holding someone else's token cannot accept it.
- Accepting twice concurrently creates exactly one membership.
- Pending assignments become `user_assignments` on acceptance.
- The raw token appears in no response body, log line or audit row (asserted by scanning captured
  logs in the test).
- Resend invalidates the previous token.
- Invitation emails are sent through the Resend API, not Supabase (asserted against a stubbed
  Resend client; no live key in CI).

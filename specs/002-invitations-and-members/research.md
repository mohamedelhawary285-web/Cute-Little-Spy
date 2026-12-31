# Research: Invitations, Sign-in and Members

**Date**: 2026-12-26 · **Spec**: [spec.md](./spec.md) · **Plan**: [plan.md](./plan.md)

Each item gives the decision, the reason, and what was rejected. Nothing is left open.

## R1. Sign-in runs on the web server

- **Decision**: A Server Action calls `POST /auth/sign-in`, then installs the returned session with `setSession` on the server client, which writes the cookies. Setting a password and signing out are Server Actions too.
- **Why**: D48 requires sign-in through the API. The existing ESLint rule already forbids the direct call.
- **Rejected**: Calling the API from the browser. The API is not reachable from the browser today and would need CORS rules.

## R2. The visitor's address must reach the API safely

- **Finding**: `_origin()` in `routers/auth.py`, `_client_ip()` in `security_events.py` and the general limiter in `main.py` use the address that connects to the API. With R1 that is the web server, so **all visitors would share one limit** of 100 failures and 20 addresses an hour. After twenty different people sign in within an hour, the next one is refused.
- **Decision**: The web server sends `X-Client-Address` with `X-Web-Proxy-Secret`. The API uses the address only when the secret matches (constant-time comparison) and the value is a valid IP address; otherwise it uses the connecting address. One helper, `api/security/client_address.py`, serves all three places.
- The web server reads the visitor's address from one header named by `CLIENT_ADDRESS_HEADER`. The deployment sets it to the header its own edge overwrites. Unset means no address is sent.
- **Rejected**: Trusting `X-Forwarded-For` from anyone (a visitor can fake it), and a list of trusted addresses (container addresses change).

## R3. Email links open our page, not Supabase's

- **Finding**: The templates use `{{ .ConfirmationURL }}`. Supabase documents that email scanners open it and use it up, and that the session then arrives in a URL fragment the server cannot read.
- **Decision**: `magic-link.html` and `recovery.html` link to `{{ .SiteURL }}/en/auth/confirm?token_hash={{ .TokenHash }}&type=…` (`/ar/` in the Arabic block). The page shows a button. Pressing it calls a new API route, `POST /auth/confirm`, from a Server Action, which installs the returned session as in R1.
- **Why through the API**: D48 and constitution VI. The route counts failures against the visitor's address (the existing `origin` limit of 100 an hour, reserved first and given back on success as in R9) and records `session.started` or `session.refused`, as password sign-in does. A dead link is recorded as `invalid_credentials`, so the recorder needs no change.
- **Consequence**: The two templates must also be changed in each hosted project. The callback allow-list stays as it is.
- **Rejected**: Calling `verifyOtp` from the web server. The sign-in would be missing from the audit log and the limits. Also a six-digit code. It works, but the spec promises a link.

## R4. The invitation secret travels in the URL fragment

- **Decision**: The invitation link is `{WEB_BASE_URL}/{locale}/invite/accept#token=…`. The page reads the fragment, hands it to a Server Action that stores it in a protected cookie (`invite`: httpOnly, Secure, SameSite=Lax, 24 hours), and removes it from the address bar.
- **Why**: A fragment is never sent to a server, so it cannot appear in an access log or a referrer (FR-023, SC-007). A query string would be in every edge log.
- The cookie also brings a person back after they sign in. On another device they open the invitation email again.
- **Consequence**: `invitations.md` §2 shows `?token=` and must be corrected. The page needs JavaScript and says so without it.
- **Rejected**: Putting the token in the password email's return address. It would need a pattern in the exact callback allow-list.

## R5. Joining without an account

- **Decision** (29 December 2026, D80; it replaces the two calls of D39): the invitation page asks for the name, the invited address and the password, and one call joins. The API creates the account with the service role (`POST /auth/v1/admin/users`, with the password, `email_confirm: true`, `app_metadata.created_by = "invitation"`), signs in with that password and the publishable key, and accepts as that person.
- **Why**: The invitation already proves the address, so a second email only delayed people. The service role gains nothing: it can still only create, it signs nobody in and it makes no membership.
- `app.invitation_next_step(token_hash)` tells the API which case applies. The page asks it when the link opens, without a password, and nothing changes. Its answer `set_password`, an account nobody has used, counts as an account that exists.
- **An account that exists is never changed**, so a link that was passed on opens nobody's account. The person types the invited address, and a wrong one counts towards the limit of 20 failures. What is left: before it is used, whoever holds the link and knows that address can open an account for it. The product owner's choice of one email accepts this.
- GoTrue applies its password rule, and in production its check for leaked passwords, on this path too (measured on v2.200.0: `422 weak_password`; v2.177.0 did not, so action A23 must check this path in production). The API also refuses less than 10 characters, and more than the 72 bytes GoTrue reads.
- The one service-role function lives in `api/security/invited_account.py`. The attempt is audited and committed **before** the account is created, and the result after it, so no service-role write can go unrecorded. `app.record_invited_account` inserts both entries itself, because `audit.write` refuses callers who are not members.
- **Rejected**: Setting the password through a recovery link made by the service role. It works for every account, so it is a wider power than creating one.

## R6. Accepting stays one database function

- **Decision**: Replace `app.accept_invitation(bytea)` with `(bytea, text)`. It also saves the name and creates the assignments. Every existing guard stays. The missing-name refusal comes **after** all validity checks, so it reveals nothing.
- Planned regions are locked, and those that no longer exist are counted in `skipped_regions`.
- **Rejected**: Separate API calls for the name and regions. They could leave a half-joined member (FR-027).

## R7. Expired invitations must stop blocking

- **Finding**: `invitations_one_live_per_email` counts expired rows, because an index cannot use the current time.
- **Decision**: Add `expired_at`, add it to the index condition, and stamp it in a trigger before an insert for the same tenant and address. A nightly job stamps the rest. The API still compares `expires_at` with the current time, so the status is right before the job runs.
- **Resend order**: revoke the old row, insert the new one, then set `superseded_by`. The index and the foreign key allow no other order. `superseded_by` wins when the status is worked out.

## R8. Sending email

- **Decision**: `api/mail.py` posts to the Resend API with `httpx`. Sending starts after the transaction commits, as a tracked background task like `security_events`. The row goes from `sending` to `sent` or `failed`. A row still `sending` after two minutes is reported as `failed`.
- **Why not the queue**: a queued message would store the raw link secret in the database, which constitution VI forbids.
- "Sent" means Resend accepted it. Bounces are not tracked in this release; SC-002 is measured in the Resend dashboard.
- Texts are plain Python templates in `api/mail_texts.py`, one per language, values escaped.

## R9. Limits

- **Emails**: count invitation rows created in the tenant in the last 60 minutes, under an advisory lock (`app.invitation_send_wait`). Each email is one row, so no counter is needed.
- **Failed acceptances**: `app.throttle_check_and_count` with a new scope `invite_origin`. The attempt is reserved first and given back when it did not fail.
- **Finding**: The API may not give back a single attempt today: `app.throttle_refund_one` is granted to nobody, and `app.throttle_refund` needs an email address. `app.origin_attempt_refund` (`0068`) allows it for the two visitor limits only, so nobody can reset the limit of an email address with it.

## R10. Session length

- **Decision**: Supabase's own settings: `[auth.sessions] timebox = "720h"`, `inactivity_timeout = "168h"`. They are checked at the next refresh, so they take effect up to one hour late (`jwt_expiry`).
- Hosted projects need the Pro plan (A23). The free development project does not enforce them; the local stack does, and the tests run there.
- **Rejected**: Our own session table. It would duplicate Supabase for a project that never holds customers.

## R11. After a password change

- **Decision**: Sign out every other session (`scope: 'others'`). The spec does not say; this is the safe default because a reset often follows a stolen password.

## R12. Current tenant

- **Decision**: The existing `active-tenant` cookie, httpOnly, one year. `/[locale]/enter` (a route handler) reads `/me`, sets the cookie and redirects: one usable tenant → its first page; the remembered one if still a member; otherwise `/choose-tenant`; none → `/no-tenant`; suspended → `/suspended`.
- Signing out keeps the cookie, so that signing in again on this device opens the same tenant (US6 scenario 3; product owner, 28 December 2026). `/enter` reads `/me` before it uses it.
- Every form sends the tenant it was drawn for. `apiForForm()` refuses the save when it differs from the cookie (FR-041).
- After sign-out and on `/app/**`, responses are `no-store`, and a page restored by Back reloads itself.

## R13. Names and addresses

- `app.member_emails(tenant)` returns addresses to Owners, Admins and Analysts. `auth.users` stays unreadable.
- `app.audit_actor_names(tenant, ids)` returns names for people who appear in that tenant's audit log, former members included, and marks erased people.

## R14. Keeping addresses

- **Decision**: A nightly `pg_cron` job, `app.erase_stale_invitations()`. Ninety days after an unaccepted invitation ended, the address becomes `erased+<invitation id>@erased.invalid` and `email_erased_at` is set.
- It also clears the **sign-in account** when all five hold: it was created by an invitation, has no membership, never accepted an invitation (no `invitation.accepted` entry as actor), has no live invitation, and is not a platform operator. Without this the address would survive in `auth.users` (SC-012). Accepting removes the `created_by` mark, because the audit entry goes when its tenant is deleted, and a person who joined must be kept. "No live invitation" means none that still holds the address.
- An account with no history is **deleted**. One that ever signed in has audit entries, and their foreign keys (`on delete restrict`) forbid deletion. It goes through the existing `app.erase_person`, which replaces the address and disables the account.
- The job is scheduled only where `pg_cron` exists, as in `0014`. `quickstart.md` checks that on hosted projects.

## R15. Region names for a Field Supervisor

- **Finding**: `GET /regions` refuses that role, so "My area" could show only ids.
- **Decision**: `GET /assignments` also returns `region_name_en` and `region_name_ar`. That role already gets only its own rows.
- **Rejected**: Opening `GET /regions` to them, which spec `001` forbids.

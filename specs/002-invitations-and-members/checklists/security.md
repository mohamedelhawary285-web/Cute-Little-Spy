# Security review of spec 002 (T105)

30 December 2026, by Claude Code. Read: migrations `0068` to `0073`, every API route of sign-in, invitations, members, regions, assignments and the activity log, the web server's account and administration code, `proxy.ts`, both emails, and the known holes of every package.

## Found and fixed

`docs/architecture/security.md` §7 already asked for S1 to S3; the code did not do them.

| # | Found | Risk | Fix | Proof |
|---|---|---|---|---|
| S1 | Scripts in a page could read the session cookies: `@supabase/ssr` writes them that way unless told otherwise | A script that gets into a page could take the session away and use it elsewhere | `apps/web/src/lib/auth/session-cookie.ts`, used by both places that write a session: httpOnly, Secure, SameSite=Lax | `e2e-prod/account.spec.ts`, "the session is out of reach of scripts" |
| S2 | Another site could show the app in a frame | A signed-in person could be tricked into pressing a button, such as "Remove member" | `frame-ancestors 'none'` in `public-addresses.ts` | the same test, and `public-addresses.test.ts` |
| S3 | Answers did not forbid guessing a file's type | A file could be run as something it is not | `X-Content-Type-Options: nosniff` for every address, in `next.config.mjs` | the same test |
| S4 | A download of the activity log was not in the log, against Principle VI of the constitution (found by the converge check) | Nobody could see who took the team's history out | T111: each download is recorded with its filter and the number of entries | `test_audit_log.py`, "a download is recorded and reading is not" |

## Checked, nothing to fix

- [x] **Who may do what**: decided by the API from the database on every request; pages only hide what is refused. `test_role_matrix.py` fails for any route without a row, and `e2e-prod/roles.spec.ts` asks for every page as every role.
- [x] **Other teams**: every query carries the team and row-level security applies below it. A form that was drawn for another team is refused (`form-tenant.ts`).
- [x] **Invitation secret**: 32 random bytes, only its SHA-256 is stored, it travels in the part of the address no server receives, and stays in an httpOnly cookie for 24 hours. `_secret_watch.py` looks for it in every log line, answer and audit row of the API suite.
- [x] **Every dead link gives one answer**, whatever the reason, and 20 dead links an hour stop a visitor.
- [x] **Joining**: a new person must type the invited address, and an account that exists is never changed. Two people with the same link: the row is locked, and one of them joins.
- [x] **The service key** is read by the API process only, for creating an account (`invited_account.py`) and for pictures (`picture_files.py`). It is not in the web server's environment or in the built pages.
- [x] **Database functions** of this spec run with an empty search path; `anon` may run none of them, and the clean-up is for the service role only.
- [x] **Sign-in**: a wrong password and an unknown address get the same answer; tries are limited per address and per visitor; a visitor's address is believed only with the shared secret, compared in constant time.
- [x] **Going on after sign-in**: only a plain path inside the app in the same language is followed.
- [x] **Sessions**: 7 days without use, 30 days at most (hosted: needs the Pro plan, T107). A new password ends every other session.
- [x] **Owner rules**: only an Owner makes or changes an Owner, and the last one cannot leave. Both are also enforced in the database.
- [x] **The Excel file**: a cell that starts like a formula is made harmless; the file is private and never stored by a cache.
- [x] **Logs** hold no address, link or password.
- [x] **Secrets in the change**: none.

## Known, not fixed here

| # | What | Why it stays |
|---|---|---|
| K1 | Pages do not limit which scripts may run (`script-src`) | It needs a one-time code on every page, which `public-addresses.ts` already names as a decision of its own. S1 lowers what a script could do |
| K2 | `pillow` 13.0.0: CVE-2026-137940 | No fixed version exists. It needs `ImageMath` and a TIFF picture; we use neither |
| K3 | `minimatch`: GHSA-p9q2-3w37-w9wr | Used only by the lint tool, on our own files |
| K4 | The edge must overwrite `CLIENT_ADDRESS_HEADER` | Can only be checked on the hosted project (T107, step 3) |

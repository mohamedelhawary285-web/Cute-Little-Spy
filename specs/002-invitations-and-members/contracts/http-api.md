# HTTP API

Paths, methods and existing fields stay as frozen by spec `001`. Everything below is an **optional addition** or fills in a route that answers 501. Regenerate `contracts/openapi.foundation.json` and `packages/api-client`, and add a `CHANGELOG.md` entry, in the change that builds a route.

## Invitations (Owner, Admin)

| Route | Behaviour |
|---|---|
| `GET /invitations` | Newest first. `status` filters by the worked-out status |
| `POST /invitations` | 201. New optional body field `locale` (`en`, `ar`). Without it: the tenant's default |
| `POST /invitations/{id}/resend` | 201 with the new invitation, which keeps the address, role, language and regions. From pending or expired; otherwise 409 `conflict` |
| `DELETE /invitations/{id}` | 204. From pending only; otherwise 409 `conflict` |

New response fields on `Invitation`: `locale`; `email_status` (`sending`, `sent`, `failed`); `invited_by_name` (null when unknown); `skipped_regions`; `email_erased` (true: show "address erased", not the placeholder).

Refusals: `invitation_exists`, `already_member`, `planned_regions_invalid`, `forbidden` (Admin and an Owner invitation, resend included), and `rate_limited` with `Retry-After` after 50 emails in an hour. A region from another tenant gives `planned_regions_invalid`, whether or not it exists.

## `POST /invitations/accept`

No tenant header. New optional body fields `full_name` (`data-model.md` `Person.full_name`), and, only for a person with no account (D80), `email` (the invited address) and `password` (10 characters to 72 bytes).

| Caller | Invitation | Answer |
|---|---|---|
| anyone | cannot be used | 400 `invitation_invalid`, always the same body |
| signed out, no password | address has no account | 200 `account_required`; nothing changes |
| signed out, password but not the invited `email` | address has no account | 422 `invitation_email_mismatch`; nothing changes, and no address is named |
| signed out, password but no name | address has no account | 422 `name_required`; nothing changes |
| signed out, password, address and name | address has no account | 200 `accepted` with `tenant_id`, `role` and `session`, or 422 `password_refused` |
| signed out, with or without a password | address has an account, used or not | 200 `sign_in_required`; the account is not changed |
| signed in, other address | any | 400 `invitation_invalid` |
| signed in, invited address, no name saved or sent | usable | 422 `name_required` |
| signed in, invited address | usable | 200 `accepted` with `tenant_id` and `role` |

After 20 failures in an hour from one visitor address: 429 `rate_limited` with `Retry-After`. Only `invitation_invalid` and `invitation_email_mismatch` count as a failure. The body is never logged. `session` is the body of `POST /auth/sign-in`, and is null in every other answer.

## `POST /auth/confirm` (new, no session)

Body: `token_hash` and `type` (`email` for a sign-in link, `recovery` for a password link). Answer: 200 with the same session body as `POST /auth/sign-in`; 401 `unauthenticated` for a used, old or unknown link, always the same body; 429 `rate_limited` with `Retry-After`. The body is never logged. The outcome is recorded as in R3. The route is added to `contracts/stable.txt`.

## Members, assignments, audit log

- `GET /members`, `PATCH /members/{user_id}`: `Member` gains `email` (null only when the account has none) and `assignment_count` (T067, C1): the current assignments of a Field Supervisor, 0 for every other role.
- `PATCH` and `DELETE /members/{user_id}` take an optional `expected_role` (body; query): the role the caller saw. Another role by now is 409 `conflict`, and nothing changes.
- `POST /members/transfer-ownership`: unchanged answer, and 409 `conflict` when another change of the same members runs at that moment; nothing is saved then. After commit it emails both people in their own language.
- `GET /assignments`: `AssignmentOut` gains `region_name_en` and `region_name_ar`.
- `GET /audit-log`: `AuditEntry` gains `actor_name` and `actor_erased`. The CSV gains the same two columns **at the end**.

## Headers and settings

| Name | Where | Purpose |
|---|---|---|
| `X-Client-Address`, `X-Web-Proxy-Secret` | web → API | R2. Never logged |
| `WEB_PROXY_SECRET` | web and API | The shared secret. Without it the API ignores the address |
| `CLIENT_ADDRESS_HEADER` | web | The header the edge overwrites with the visitor's address |
| `RESEND_API_KEY`, `MAIL_FROM`, `WEB_BASE_URL` | API | Email. Without a key every send is `failed` |
| `MAIL_API_URL` | API | Defaults to Resend. Tests point it at a stand-in |

The product owner enters all secret values.

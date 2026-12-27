# SQL Interface

All functions are `security definer` with `set search_path = ''`. `execute` is revoked from `public` and `anon`, then granted as listed.

| Function | Granted to | Behaviour |
|---|---|---|
| `app.origin_attempt_refund(p_scope text, p_key_hash bytea) returns void` | `authenticated`, `service_role` | Gives back one attempt of this hour, never below zero. Accepts only the scopes `origin` and `invite_origin`; anything else, `email` included, is `22023` |
| `app.accept_invitation(p_token_hash bytea, p_full_name text default null) returns uuid` | `authenticated` | Replaces the one-argument version, which is dropped. Keeps every guard of `0010`. Uses `app.current_uid()`. Then, in order: missing name → `P0025`; membership; name; assignments; `skipped_regions`; `accepted_at`; audit |
| `app.invitation_next_step(p_token_hash bytea) returns table (step text, email text)` | `authenticated` | `step` is `invalid`, `create_account`, `set_password` or `sign_in`. `email` is null for `invalid` and `sign_in`. A suspended tenant is `invalid` |
| `app.record_invited_account(p_token_hash bytea, p_user_id uuid default null) returns void` | `authenticated` | Without a user: writes `invitation.account_requested`, called and committed before the account is created. With one: writes `invitation.account_created`. Both with actor type `service` and no actor. It inserts these two fixed entries into `audit_log` itself, because `audit.write` refuses a caller who is not a member (`42501`), and this caller is signed out. Refuses (`P0002`) unless the invitation is live and, with a user, the account has its address |
| `app.invitation_send_wait(p_tenant uuid, p_limit integer default 50) returns integer` | `authenticated` | Owner or Admin only (`42501`). Takes an advisory lock per tenant. Returns 0, or the seconds until the next email is allowed |
| `app.member_emails(p_tenant uuid) returns table (user_id uuid, email text)` | `authenticated` | Owner, Admin or Analyst of that active tenant; anyone else gets no rows |
| `app.audit_actor_names(p_tenant uuid, p_ids uuid[]) returns table (user_id uuid, full_name text, erased boolean)` | `authenticated` | Owner or Admin. Only ids that are actors in that tenant's log. An erased person's name is null |
| `app.erase_stale_invitations(p_now timestamptz default now()) returns integer` | `service_role` | R14. Stamps expired rows, erases addresses, deletes unused accounts or passes them to `app.erase_person`, writes one platform audit row when something changed |

**Trigger** `tg_invitations_before_insert`: stamps `expired_at` on expired rows for the same tenant and address, raises `P0026` when the address belongs to a current member, and raises `P0027` when planned regions are given for another role or do not belong to the tenant.

**Job** `invitation-housekeeping`: `23 2 * * *`, only where `pg_cron` is installed.

## Error codes

| Code or constraint | API problem | Status |
|---|---|---|
| `P0002` | `invitation_invalid` | 400 |
| `P0025` | `name_required` | 422 |
| `P0026` | `already_member` | 409 |
| `P0027` | `planned_regions_invalid` | 422 |
| `23505` on `invitations_one_live_per_email` | `invitation_exists` | 409 |

## Migrations

| File | Content |
|---|---|
| `0068_origin_limits.sql` | Throttle scope `invite_origin`, `origin_attempt_refund` |
| `0069_invitation_workflow.sql` | Columns, checks, index, grants, trigger, `invitation_send_wait` |
| `0070_erased_callers.sql` | `is_platform_admin`, `shares_active_tenant`, `assigned_region_ids`, `in_assigned_scope` and `erase_person`: an erased caller is nobody, and an expired invitation stays expired |
| `0071_accept_invitation.sql` | `accept_invitation`, `invitation_next_step`, `record_invited_account` |
| `0072_invitation_housekeeping.sql` | `erase_stale_invitations` and its job |
| `0073_member_directory.sql` | `member_emails`, `audit_actor_names` |

If another branch takes one of these numbers first, use the next free ones in the same order.

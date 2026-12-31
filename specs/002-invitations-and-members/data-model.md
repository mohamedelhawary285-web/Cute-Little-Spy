# Data Model: Invitations, Sign-in and Members

**Date**: 2026-12-26 · **Decisions**: [research.md](./research.md) · **Functions**: [contracts/sql-interface.md](./contracts/sql-interface.md)

No new table. `public.invitations` gains columns, one function is replaced, and new functions are added. Memberships, regions, assignments and both audit logs keep the shape of spec `001`.

## Invitation (`public.invitations`)

Existing fields that matter here:

| Field | Rule |
|---|---|
| `Invitation.email` | Trimmed, lower case, valid address, at most 320 characters. Immutable for a client. Replaced by the nightly job (R14) |
| `Invitation.role` | One of the five membership roles. `owner` only from an Owner. Immutable |
| `Invitation.token_hash` | SHA-256, 32 bytes, unique. Never readable by a client |
| `Invitation.pending_assignments` | Array of at most 100 region grants. Must be empty unless the role is `field_supervisor`. Every region belongs to the tenant when it is saved |
| `Invitation.expires_at` | Exactly 7 days after creation |
| `Invitation.superseded_by` | The replacement row in the same tenant |

New fields:

| Field | Type | Rule |
|---|---|---|
| `Invitation.locale` | text, not null, default `'en'` | `en` or `ar`. Immutable. The API fills in the tenant's default when it is not sent |
| `Invitation.email_status` | text, not null, default `'sending'` | `sending`, `sent` or `failed` |
| `Invitation.email_status_at` | timestamptz, not null, default `now()` | When the status last changed |
| `Invitation.expired_at` | timestamptz, null | Set once, never before `expires_at` |
| `Invitation.skipped_regions` | smallint, not null, default 0 | 0 to 100. Set only on acceptance |
| `Invitation.email_erased_at` | timestamptz, null | Set by the nightly job. Never on an accepted invitation |

Rows that exist before the migration get `email_status = 'failed'`: no email was ever sent for them.

**Unique**: one row per `(tenant_id, email)` where `accepted_at`, `revoked_at`, `superseded_by` and `expired_at` are all null.

**Client grants**: read all new fields; insert `locale`; update `email_status` and `email_status_at` only.

### Status (worked out, never stored)

First match wins:

1. `superseded_by` set → **replaced** (`superseded` in the API)
2. `accepted_at` set → **accepted**
3. `revoked_at` set → **revoked**
4. `expired_at` set or `expires_at` passed → **expired**
5. otherwise → **pending**

| From | Action | To |
|---|---|---|
| none | Invite | pending |
| pending | Accept | accepted |
| pending | Revoke | revoked |
| pending, expired | Send again | replaced, plus a new pending row |
| pending | Seven days pass | expired |
| revoked, expired, replaced | 90 days pass | same status, address erased |

Accepted, revoked and replaced invitations cannot be sent again or revoked.

## Person (`public.profiles`)

| Field | Rule |
|---|---|
| `Person.full_name` | Saved on acceptance when it is empty: trimmed, 1 to 200 characters. An existing name is never changed by accepting. "Empty" means that the account brought no name and the profile still holds the one that `0006` makes from the address, because the column itself is never null |

## Sign-in limit (`public.auth_throttle`)

| Field | Rule |
|---|---|
| `SignInLimit.scope` | `email`, `origin`, and new: `invite_origin` |

## Audit actions added to the registry

`invitation.resent`, `invitation.revoked`, `invitation.account_requested`, `invitation.account_created` (tenant log); `invitation.addresses_erased` (platform log, a count only). `invitation.created` and `invitation.accepted` exist already. Entries hold ids, the role and counts. They never hold an address or a link secret.

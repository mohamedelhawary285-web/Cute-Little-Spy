# 008 — Tenant Admin

## Specify input

Give tenant Owners and Admins an Admin area to manage their workspace.

- **Members**: list members with role, last sign-in and status; change roles; remove members.
  Only Owners can make or remove Admins and transfer ownership. A tenant always has at least one
  Owner.
- **Invitations**: invite by email with a role, see pending invites, resend or revoke.
- **Settings**: tenant name and logo, default language, base currency and exchange rates, AI
  confidence threshold.
- **Data management**: storage used, number of uploads and records; bulk-delete a competitor's
  data; Owner can request deletion of all tenant data (with confirmation).
- **Audit log**: searchable list of security and data events in the tenant (who, what, when),
  exportable to CSV.

User stories:
- P1: As an Admin, I invite, re-role and remove members.
- P2: As an Admin, I change tenant settings (currency, language, AI threshold).
- P2: As an Owner, I view and export the audit log.
- P3: As an Owner, I transfer ownership.

## Plan notes

- Reuses 001 tables; role changes and removals via `api` with server-side checks plus RLS.
- Audit log is append-only (no UPDATE/DELETE policies; inserts via security-definer function).

# 009 — Platform Admin

## Specify input

Give the platform operator a separate admin area, visible only to platform admins.

- **Tenants**: create a tenant (name, country, default language) and invite its first Owner;
  list tenants with status, members, storage, uploads and AI usage; suspend and reactivate a
  tenant; delete a tenant's data after a confirmation step.
- **Users**: search users across tenants, see their memberships and last sign-in, resend an
  invite, disable a user.
- **Usage**: per tenant and per month — uploads, storage, records, AI tokens and estimated AI
  cost, exports. Usage is the basis for future billing.
- **System health**: job queue depth, failed jobs with error messages, retry.

Platform admins do not see tenant business data by default. Every platform-admin action is
audited.

User stories:
- P1: As the operator, I create a tenant and invite its Owner.
- P1: As the operator, I suspend and reactivate a tenant.
- P2: As the operator, I see monthly usage per tenant.
- P2: As the operator, I see and retry failed jobs.

## Plan notes

- Route group `/platform` in `web`; `api` endpoints under `/platform/*` require
  `platform_admins` membership and use the service role, with every call audited.
- Usage from `ai_usage`, `uploads`, `storage.objects` aggregated nightly into `usage_monthly`.

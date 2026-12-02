# 010 — Hardening and Launch

## Specify input

Prepare Cute Little Co Spy AI for production use by pilot customers.

- Security review: RLS coverage report, dependency vulnerability scan, upload abuse tests,
  rate limits on auth and upload endpoints, security headers, secrets audit.
- Arabic QA: every screen, chart, map, email and PDF checked in Arabic RTL.
- Performance: dashboard and upload targets from specs 004 and 006 met on prod-sized data.
- Reliability: backups and restore test, error monitoring, uptime checks, job failure alerts.
- Production environment: prod Supabase project in eu-central-1, custom SMTP for auth emails,
  custom domain with TLS, Bunny Magic Containers Frankfurt, CDN in front of the web app.
- Launch checklist and runbook: deploy, rollback, rotate secrets, restore backup, onboard a tenant.

User stories:
- P1: As the operator, I can deploy and roll back production with one documented procedure.
- P1: As a pilot user, I receive auth emails from the company's domain reliably.
- P2: As the operator, I get alerted when jobs fail or the app is down.

## Plan notes

- Supabase advisors (security and performance) must show no errors.
- Load test with k6 on dev using seeded data (20 competitors, 50k records).

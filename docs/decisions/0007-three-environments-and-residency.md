# 0007 — Three environments, promotion, and EU data residency

**Status:** **Accepted** for the hosting-region selection (D30) and for the three-environment
model (D1, D29) — the latter approved with plan v2.3 on 2026-12-02 (action **A6**). The
**residency/legal basis remains open** as **C9 / A4** · **Date:** 2026-12-02 ·
**Decisions:** D1 (revised), D29, D30
**Evidence for the region:** product owner, 2 December 2026 (Phase-0 readiness instruction §3C):
the selected hosting region is **EU / Frankfurt**. That selection is explicitly **not** a
confirmation of PDPL compliance and **not** an approval of international data transfers; the legal
and data-residency approval stays a gate before customer data is loaded (**C9**, **A4**).

## Context

Plan v2.1 had development and production only, with the pilot running on production. That leaves
nowhere to verify a release candidate at production scale, so verification would happen either on
developer data (not representative) or against customer data (not acceptable).

Separately, the whole platform sits in Frankfurt. The pilot customers are expected to be in Saudi
Arabia, where PDPL may require in-Kingdom residency, and Supabase has no Saudi region.

## Decision

Three environments: **development** (feature work, seeded fake data), **staging** (release-candidate
verification at production scale with anonymised seed data, load tests, UAT, internal pilot) and
**production** (customer data only). Production data is never copied into another environment and
never used for unfinished development testing.

Promotion is one image per commit, promoted by tag; migrations run forward-only in the order dev →
staging → prod, applied by CI and never in the dashboard; production deploys need a human approval.
Rollback is image-tag redeploy plus forward-fix migrations — no down-migrations against customer
data. Backups: Supabase Pro daily, with a full restore test before the pilot and quarterly after.

**The hosting region is EU/Frankfurt, selected by the product owner on 2 December (D30).** The
architecture is built on it: Supabase `eu-central-1` for database and storage, Bunny Magic
Containers Frankfurt for compute.

**What remains open is the legal question, not the region.** Whether Saudi PDPL requires
in-Kingdom residency for pilot customers, and what lawful transfer basis covers EU hosting if it
does not, is conflict **C9** and action **A4**. It gates **customer data** — not Phase 0, not Gate
0. If PDPL in-Kingdom residency does apply, the hosting model changes before any customer data is
loaded, and Supabase offers no Saudi region, so the realistic options are EU hosting with the
appropriate transfer basis or a self-managed in-Kingdom Postgres. Selecting the region does not
close A4, and A4 must not be reported as closed because the region was chosen.

## Consequences

- A third Supabase project is required, which exceeds the Free plan's two-project limit: the
  organisation must move to **Pro** (action A3). Staging was deliberately not provisioned in this
  revision.
- Gate 1 onward, verification happens on staging rather than dev.
- The pilot becomes a controlled release: invite-only tenant, per-tenant feature flags, a staging
  rehearsal of the same candidate, daily monitoring, and a rollback decision point 48 hours in.

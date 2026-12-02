# 0003 — Research projects are containers, not security boundaries

**Status:** **Accepted** · **Date:** 2026-12-02 · **Decision:** D25
**Evidence:** product owner, 2 December 2026 (Phase-0 readiness instruction §3C), confirming that
projects are **shared across the tenant**, are organisational containers rather than tenant or
security boundaries, and that the project filter may only **narrow** access and never expand it.
**No project-level membership restriction on access exists**, and none may be introduced without a
separate decision.

## Context

Research projects were approved as optional organisational containers within a tenant: a way to
group the competitors, uploads, observations, analyses, conversations and reports belonging to one
piece of research. The risk is that "project membership" quietly becomes a second authorization
system layered on tenancy, which would create two places where an isolation bug can live.

## Decision

`research_projects`, `project_companies` and `project_members` belong to a tenant. `project_id` is
a **nullable** column on `uploads`, `field_visits`, `observations`, `ai_conversations`,
`analysis_snapshots`, `analysis_insights` and `reports`; data without a project is fully valid and
"No project" is a first-class choice in the UI.

Project membership may **narrow** what the UI shows and may filter queries. It can never **widen**
access: RLS is evaluated on `tenant_id` and role, and no policy consults `project_members` to
grant access. A project is therefore an organising device, not a boundary.

## Consequences

- Schema and API ship in R1; the full project workspace UI is proposed for R2.
- Deleting a project never deletes its data; `project_id` is set to null.
- Tests assert that adding a user to a project grants nothing beyond their tenant role, and that
  removing them hides nothing their role otherwise permits.
- **Correction applied 2 Dec:** `architecture/roles-and-permissions.md` §2 gated the Field
  Supervisor's research-project access on "(if project member)". That made project membership a
  condition of access, which this decision forbids. The cell now reads `R S` — assigned-scope
  narrowing only — and rule 6 in that section states the prohibition explicitly.

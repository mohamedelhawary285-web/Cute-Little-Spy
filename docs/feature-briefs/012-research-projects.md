# FB-012 — Research Projects

**Added:** plan v2.2 (2026-12-02) · Release tier: schema and API **R1**, workspace UI **R2** ·
ADR 0003

## Specify input

Let a tenant group a piece of research into a **project**: a named container with a description,
an objective, optional start and end dates, and a status of active or archived.

A project gathers the competitors it concerns, and the uploads, store visits, observations,
analyses, AI conversations and reports produced for it. Anything in the tenant can optionally
belong to a project, and anything can exist without one — "No project" is always a valid choice,
and existing data is never forced into a project.

A project can list members with a project role of lead, contributor or reader. Project membership
decides what the interface puts in front of someone; it never changes what they are allowed to
see. A Viewer added to a project is still a Viewer, and an Analyst not in a project still has
their tenant-wide access.

Archiving a project hides it from the default list and keeps all its data. Deleting a project
never deletes data: the items simply stop belonging to a project.

User stories:
- P1: As an Analyst, I create a project, add competitors to it, and attach uploads to it.
- P1: As an Analyst, I filter uploads, visits, analyses and conversations by project.
- P1: As any user, I work without a project and nothing requires me to pick one.
- P2: As an Analyst, I open a project and see everything attached to it in one place.
- P2: As a Company Admin, I add and remove project members.
- P3: As an Analyst, I archive a finished project and restore it later.

Success criteria: adding a user to a project grants them nothing they did not already have, proven
by test; removing a project leaves its data intact.

## Plan notes

- Tables `research_projects`, `project_companies`, `project_members`, all with composite foreign
  keys; nullable `project_id` on `uploads`, `field_visits`, `observations`, `ai_conversations`,
  `analysis_snapshots`, `analysis_insights`, `reports`.
- **No RLS policy may consult `project_members`.** Project scope is a query filter that can only
  narrow a result the caller may already see.
- R1 ships the schema, the API and a minimal list plus attach control; the project workspace page
  is R2.

## Carried obligations from specs 004/005/010

Obligations this brief's spec (`009-research-projects`) inherits from earlier specs. Each is one
item with its source; none is a requirement to implement in this brief.

- **`research_project_companies` unblocks spec 010 T070–T072, T074 and T075** (the four skipped tests in `apps/api`: `test_comparison_figures.py`, `test_cross_tenant_analysis.py`, `test_executive_dashboard.py`; `specs/010-comparison-and-dashboard/tasks.md:580-582,587-588`).

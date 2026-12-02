# 0008 — Two release tiers instead of one fixed date

**Status:** Proposed (blocks P0) · **Date:** 2026-12-02 · **Decisions:** D31, D32

## Context

The launch date has been treated as fixed at 29 January. Two things changed. First, the scope grew:
this revision adds the six-role model with assignment scoping, field operations, research projects,
AI chat, a reports module and a third environment. Second, the calendar is shorter than it looked —
on the Saudi Sunday–Thursday week there are **42 working days** from 2 December to 28 January, and
29 January is itself a Friday.

ADR 0001 (D15) had already trimmed scope to protect the date. Trimming further would start removing
things the pilot exists to test.

## Decision

Two tiers. **R1 Pilot Core on Thursday 28 January 2027** contains what a pilot customer actually
exercises: tenancy and roles, invitations, our company and competitors with products and pricing,
locations and photos, field operations, ingestion with the full review lifecycle, AI extraction,
unified comparison, the executive dashboard, AI chat, exports, team management, platform admin, and
the three environments with backups. **R2 MVP Complete on Thursday 11 March 2027** contains sales
and campaigns UI, AI insights, analytical dashboards, the research-project workspace, the report
builder, the items D15 deferred, and per-purpose AI provider tuning with the usage-detail UI —
**not** additional AI providers, which all ship in R1 under D26 and D46. Scheduled reports are
explicitly
deferred with a decision due at Gate 2.

All milestones move to Thursdays (D31), since Dec 4, Dec 11, Jan 9 and Jan 29 are all weekend days
in Saudi Arabia.

Nothing is removed from the product. Items move between releases, and `traceability.md` records the
tier of every requirement.

## Consequences

- The January pilot survives, with six extra weeks of real feedback feeding R2.
- The alternative — one release at 11 March — costs that feedback; the option of full scope on 28
  January is not recommended, because the first work to be compressed would be the cross-tenant
  tests and the approval-integrity rules, where a defect is unrecoverable.
- This ADR requires product-owner approval before P0 begins (conflict C6, action A6).

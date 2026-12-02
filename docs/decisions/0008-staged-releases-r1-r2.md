# 0008 — Two release tiers instead of one fixed date

**Status:** **Accepted** · **Date:** 2026-12-02 · **Decisions:** D31, D32
**Approved by the product owner on 2026-12-02**: the two-tier structure under conflict **C6**, and
the rebaselined dates under conflict **C11** — **R1 Thu 4 Feb 2027**, **R2 Thu 18 Mar 2027**.

> **Dates rebaselined by conflict C11 (2 Dec).** This ADR decides the two-tier **structure**, which
> is unchanged. Its dates assumed a Wed 2 Dec Phase 0 start that **did not happen** — the entry
> criteria were never met and the window lapsed un-started. The dates below are therefore superseded:
> **R1 is now Thursday 4 February 2027** and **R2 Thursday 18 March 2027**, a one-week shift that
> preserves all 42 working days to R1. Arithmetic in `../implementation-plan.md` §10.3. The original
> dates are retained below as the record of what was decided and why.

## Context

The launch date has been treated as fixed at 29 January. Two things changed. First, the scope grew:
this revision adds the six-role model with assignment scoping, field operations, research projects,
AI chat, a reports module and a third environment. Second, the calendar is shorter than it looked —
on the Saudi Sunday–Thursday week there were **42 working days** from 2 December to 28 January, and
29 January is itself a Friday. (Those same 42 working days now run from 9 December to the
rebaselined R1 of 4 February 2027 — the C11 shift changed the window, not its length.)

ADR 0001 (D15) had already trimmed scope to protect the date. Trimming further would start removing
things the pilot exists to test.

## Decision

Two tiers. **R1 Pilot Core** — originally Thursday 28 January 2027, **rebaselined to Thursday 4
February 2027** by C11 — contains what a pilot customer actually
exercises: tenancy and roles, invitations, our company and competitors with products and pricing,
locations and photos, field operations, ingestion with the full review lifecycle, AI extraction,
unified comparison, the executive dashboard, AI chat, exports, team management, platform admin, and
the three environments with backups. **R2 MVP Complete** — originally Thursday 11 March 2027,
**rebaselined to Thursday 18 March 2027** by C11 — contains sales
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

- The early pilot survives — now **February** rather than January after C11 — with roughly six
  extra weeks of real feedback feeding R2.
- The alternative — one release at R2 — costs that feedback; the option of full scope on the
  original 28
  January is not recommended, because the first work to be compressed would be the cross-tenant
  tests and the approval-integrity rules, where a defect is unrecoverable.
- This ADR required product-owner approval before P0 could begin, and **it was given on 2026-12-02**:
  the two-tier structure under conflict **C6** and the rebaselined dates under conflict **C11**, both
  approved explicitly and separately (`../open-items.md` §7.1).

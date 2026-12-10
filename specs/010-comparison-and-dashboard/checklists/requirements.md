# Specification Quality Checklist: Unified Comparison, Executive Dashboard and Snapshots

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-12-09
**Feature**: [spec.md](../spec.md)

## Content Quality

- [~] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [~] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [~] No implementation details leak into specification

## Notes

Three items are marked `[~]` for the same reason, and it is the same reason spec `004`'s checklist
marks them: this is a database-first project whose architecture documents are approved and binding,
and the two product requirements this spec covers are specified in `docs/traceability.md` against
named artefacts — `v_approved_*`, `analysis_snapshots`, `GET /analysis/comparison`,
`GET /analysis/dashboard/executive`, `/app/comparison`. Naming them is how this spec stays
traceable to the approved plan, so they are named where traceability requires it:

- **Where named**: the header block, Clarifications, "Where this spec sits", Assumptions and
  Dependencies — all of which exist to bind this spec to its documents of record.
- **Where not named**: the **functional requirements, the user stories, the acceptance scenarios,
  the edge cases and the success criteria** — the parts a reviewer tests against. These are written
  in product language throughout: "figure", "filter set", "comparison set", "presence", "stale",
  "approved data". FR-001–FR-037 name no table, route, queue or framework. SC-001–SC-012 name no
  technology.

Two domain terms do appear in requirements and are deliberate, not leakage: **`reopen_review`** and
**`allow_with_audit`** (FR-019, FR-020) are the product names of the tenant's two approved-edit
policies as the product owner approved them in `data-lifecycle.md` §6 and as they appear in the
tenant settings screen. Paraphrasing them would make the requirement less testable, not less
technical.

### Items that passed with changes made during validation

- **Success criteria are technology-agnostic** — initially failed. SC-003 read "requests served
  from a fresh snapshot" and SC-011 read "changes no stored aggregate value (idempotence)", both of
  which describe the mechanism rather than the outcome. Rewritten to "repeat readings of an
  unchanged question" and "repeating the same computation changes no figure's value". Now passes.

### Resolved without a [NEEDS CLARIFICATION] marker

Six questions that would each have been a marker were settled from the approved documents and are
recorded in the spec's Clarifications section with the document that settles each.

### Closed by `/speckit-clarify`, 2026-12-09

Five questions were put to the product owner and answered. All five are recorded in the spec's
Clarifications section and integrated into the requirements:

1. **The KPI set of FR-016** — confirmed as the nine specified. Assumption 1 now records a decision.
2. **Period granularity** — calendar month, quarter or year in the tenant's timezone; no free-form
   range and no rolling window in R1. New **FR-002a**, new glossary entry.
3. **Cold-request behaviour** — compute inline up to 5 seconds, then hand off to the "computing"
   state FR-026 already defines. **FR-030** rewritten; new **SC-013**.
4. **Freshness** — 60 seconds, with recomputation started by the approval and the periodic sweep
   demoted to a backstop. **FR-027** and **FR-029** rewritten; assumption 3 now records a decision.
5. **Comparison maximum** — ten competitors, an eleventh refused with the maximum stated.
   **FR-012** confirmed; assumption 2 now records a decision.

### Still open, by design

- Whether a Field Supervisor should eventually get a scope-narrowed dashboard (assumption 5). Out
  of scope for R1 either way: FR-022 refuses the route, which narrows access and breaches nothing.
  If it is wanted, it is a per-assignment aggregate and an R2 requirement.

### Raised during clarification, not this spec's to fix

`api-contracts.md` marks every `GET /analysis/*` route `S` (contract frozen), but
`analysis_snapshots` is a **P3.1** table that does not yet exist. This is the same class of marker
error that document's v1.1 corrected for `/fx-rates` and `/platform/*`: "an endpoint may only be
`S` once its tables and RLS exist" (Constitution, Development Workflow). It belongs on the P3 entry
checklist, not in this spec.

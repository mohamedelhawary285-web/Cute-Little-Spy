# Specification Quality Checklist: Foundation — Tenancy, Roles, Regions and Assignment Scope

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-12-02
**Feature**: [spec.md](../spec.md)
**Validation iterations**: 4 (fourth after `/speckit-clarify` and `/speckit-analyze`, 2026-12-03)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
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
- [x] No implementation details leak into specification

## Validation record

**Iteration 1 — two issues found and fixed.**

| Item | Issue | Resolution |
|---|---|---|
| Success criteria are technology-agnostic | SC-001, SC-002 and FR-005 described verification as inspecting "the whole catalogue" and counted "tables" — both leak the storage model into a document that is meant to survive a change of it | Reworded to "every collection of company information" and "inspecting everything that exists rather than a maintained list". The *behaviour* required is unchanged: coverage must be proven by enumeration, not by a hand-maintained list |
| No implementation details | Draft requirements named specific refusal codes for the four failure outcomes | Replaced with "MUST distinguish, with different outcomes" (FR-010), leaving the codes to the API contract where they belong |

**Iteration 2 — one item did not pass, by design at the time.**

| Item | Status | Detail |
|---|---|---|
| No [NEEDS CLARIFICATION] markers remain | **Was open, now closed** | One question was outstanding: **Q1**, on whether re-roling a Field Supervisor withdraws their live region assignments. Answered in iteration 3 |

**Iteration 3 — `/speckit-clarify`, 2026-12-02. All 16 items pass.**

Five questions were asked and answered; each is recorded in the spec's `## Clarifications` section
and integrated into the requirements. Four were new findings from the ambiguity scan, not carried
over from drafting.

| # | Question | Answer | Where it landed |
|---|---|---|---|
| 1 | Canonical name for the customer organisation, given the "company" collision | **"Tenant"**; "company" reserved for market-research subjects | Whole document reworded; glossary added under `## Clarifications` |
| 2 | Re-roling a Field Supervisor vs. live region assignments (the open **Q1**) | **Withdraw them**, audited; no automatic revival | FR-036a; US5 scenarios 8–9; two edge cases |
| 3 | Personal-data erasure vs. the append-only audit trail | **Pseudonymise**, never delete — and without weakening FR-040 | FR-043 to FR-045; Audit Entry entity; two edge cases; one assumption |
| 4 | Failed sign-in threshold (replacing "the lowest workable threshold") | **10 per address per hour**, self-clearing, plus a per-origin cap | FR-021, FR-021a–c; US3 scenarios 7–9; SC-013; two edge cases |
| 5 | Whether refused cross-tenant attempts raise any signal | **Operator-side security log**, separate from tenant audit; thresholds deferred to `014` | FR-046 to FR-049; Security Event entity; US1 scenarios 6–7; SC-014; one assumption |

Two of these resolved defects rather than gaps. Question 3 found a direct contradiction between
FR-040's absolute append-only rule and any right to erasure; the chosen answer removed the
contradiction instead of carving an exception into FR-040, by holding the actor as an indirect
reference so that erasing a person never touches an audit record. Question 4 removed the last
unquantified adjective in the document.

**Iteration 4 — `/speckit-clarify` and `/speckit-analyze`, 2026-12-03. All 16 items still pass.**

Planning research found two external constraints that invalidated parts of the design of record, and
the resulting clarification session added nine requirements. The product owner approved the Supabase
plan change the same day.

| # | Question | Answer | Where it landed |
|---|---|---|---|
| 6 | Breached-password checking requires the Supabase Pro plan, which production was not on | **Upgrade production to Pro**; no custom product-side checker; a blocking release-gate dependency | FR-017, FR-017a, SC-015; action **A23**, conflict **C12**; `roadmap.md` Gate 3 / R1 |
| 7 | Can the per-address sign-in cap be met inside the platform's own limits? | **No** — the capable hook is Teams/Enterprise only. Authentication is proxied so the counters can live in the data store | FR-021b, FR-021d; decision **D48**; `auth_throttle_pairs` |
| 8 | Must the cross-tenant and unknown-identifier responses be indistinguishable in *timing* as well as in content? | **Yes** — byte-identical, and within 10% of median over 200 paired samples | FR-003a |
| 9 | Does a refusal the data store produces by filtering rows count as a security event? | **No** — only the four refusals the application decides; and an empty result must not gain an existence check | FR-046, FR-046a |
| 10 | Does erasing a person delete their account? | **No** — retained and disabled, never deleted, so audit actors stay distinguishable | FR-045a |

`/speckit-analyze` then found fifteen cross-artifact defects, all remediated on 2026-12-03: one
constitution gap (the end-to-end journeys for the three P1 stories had no task carrying them into
specs `002` and `003`), four task-ordering defects (the acting-tenant, role and scope dependencies
sat in later story phases than the tasks needing them), two coverage gaps (**SC-010** was not
measurable in a feature that ships no screen, and **FR-039**'s audit writes were tested but not
implemented for three of the six change categories), and eight documentation inconsistencies. No
requirement text changed except SC-010, which was rescoped to the part this feature can measure.

### Why Q1 was asked rather than defaulted

The instruction is to guess where a reasonable default exists and ask only where the choice is
genuinely open. Three of the four candidate ambiguities found during drafting were resolved from
existing project documents rather than asked:

| Candidate | Resolved by |
|---|---|
| Maximum region hierarchy depth | `design/p0-core-schema.md` line 253 and `design/p0-foundation-tables.md` §6 — **8 levels**, with a cycle guard |
| Whether ownership transfer is a distinct operation | `architecture/api-contracts.md` — an explicit Owner-only transfer operation, already marked stable |
| Whether a suspended company's members can sign in | `architecture/multi-tenancy.md` §2 overrides FB-001's wording; recorded in Assumptions |
| Whether a Field Supervisor with no assignment sees everything or nothing | Fail-closed is the only defensible default; recorded as **FR-035** |

Q1 survived because the schema answers the *membership removal* case (assignments go with it) but is
silent on the *role change* case, and the two plausible answers differ in security posture rather
than in convenience — exactly the kind of choice that should not be made silently.

## Traceability

| Source | Used for |
|---|---|
| `implementation-plan.md` §5 (P0.3, P0.4, P0.5, P0.9, P0.10) and §7 | Scope and spec ordering |
| `project-plan.md` | Phase framing, environments, goal |
| `feature-briefs/001-foundation-tenancy-auth.md` | Functional requirements, user stories, success criteria |
| `architecture/multi-tenancy.md` v1.1 | Acting-company resolution, revocation, enforcement layers |
| `architecture/roles-and-permissions.md` v1.1 | Six roles, permission matrix, assignment model |
| `design/p0-core-schema.md`, `design/p0-foundation-tables.md` | Depth cap, cycle guard, append-only audit, profile trigger |
| `design/p0-auth-and-contract.md` §2 | Authentication policy values |
| `.specify/memory/constitution.md` 1.4.0, Principles I and VI | Isolation, least privilege, audit, bilingual requirements |

## Notes

- Items marked incomplete require spec updates before `/speckit-clarify` or `/speckit-plan`.
- **No blockers remain.** Q1 was answered on 2026-12-02 and integrated as FR-036a.
- **Two items are deliberately deferred, not unresolved.** Alert thresholds and retention for the
  security log belong to the hardening spec `014`; the legal basis and timing of erasure belong to
  conflict **C9** / action **A4**. Both are named in the spec's Assumptions section, and neither
  blocks `/speckit-plan`.
- This specification covers the product foundation of P0 and P1. The enabling work of Phase 0
  (scaffold, pipeline, design tokens, generated documentation, repository hygiene) has no
  user-visible behaviour and is tracked in `phase-0-execution-checklist.md`; the programme's spec
  list contains no spec for it, deliberately.

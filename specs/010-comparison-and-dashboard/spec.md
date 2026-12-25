# Feature Specification: Unified Comparison, Executive Dashboard and Snapshots

**Feature Branch**: `010-comparison-and-dashboard`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "read phase 3 from docs/implementation-plan.md and, according to the best practices of GitHub's Spec Kit, create the third specification"

**Phase**: P3 — Intelligence and release (Sun 24 Jan → Thu 4 Feb 2027; **Gate 3 is R1**, Thu 4 Feb 2027)

**Work packages**: P3.1 (analysis, snapshots, invalidation on approval) · P3.5 (comparison and executive dashboard screens)

**Requirements source**: FB-006 · **Traceability rows 17 and 18** · **Spec order**: tenth of fifteen (`implementation-plan.md` §7)

**Governing decisions**: D5, D14, D15, D25, D27, D30, D36, D40, D47 · ADR 0002, ADR 0003, ADR 0005 · Constitution 1.4.0 Principles I, III, IV, V, VII, VIII, X

## Clarifications

### Session 2026-12-09

These six questions were answered from the approved documents of record rather than left open. Each answer cites the document that settles it; where a document is silent, the answer names the default taken and the rationale, and the Assumptions section repeats it for product-owner confirmation at `/speckit-clarify`.

- Q: FB-006 lists eight views — feature matrix, price positioning, SWOT, positioning map, market share and trends, branch location map, gap list and AI recommendations. Does this spec build all eight? → A: **No. This spec builds the two R1 requirements only: unified market comparison (traceability row 17) and the executive dashboard (row 18).** Row 19 (analytical dashboards: price-positioning detail, share and trend charts, locations map) and row 21 (AI insights: SWOT and recommendations) are committed to **R2**, and the positioning map and gap list were deferred by **D15** with their contract reserved as `draft`. Constitution Principle VII binds this directly: "build for the release tier a requirement is assigned to in `docs/traceability.md`." The eight-view brief is the R1+R2 destination; this spec is its R1 half, and `implementation-plan.md` §7 scopes spec `010` to exactly "unified comparison, executive dashboard, snapshots".

- Q: FB-006 makes "our branches vs competitor branches on a map" a **P1** story, but traceability row 19 tiers the locations map **R2**. Which wins? → A: **Traceability wins, split by layer.** Store presence is a *figure* in the comparison — `api-contracts.md` §Analysis defines `GET /analysis/comparison` as "features, price index, share, **presence**" — so **presence counts per company per region are in scope here**. The **map rendering** of those branches is row 19's locations map and is **R2**. An analyst in R1 therefore sees how many approved locations each company has in each filtered region, and compares them, without a map canvas.

- Q: May a Field Supervisor open the comparison and the executive dashboard? → A: **No, not in R1.** `api-contracts.md` gives both routes a minimum role of Viewer, and `roles-and-permissions.md` §1 scopes the Viewer to **one tenant** while the Field Supervisor is scoped to **assigned regions and stores** (`R S` in every data row of the §2 matrix). A tenant-wide aggregate cannot be narrowed to an assignment without computing a separate aggregate per assignment, which is not in P3.1. Serving the tenant-wide figure to a region-scoped user would disclose data outside their scope and breach Principle I; refusing the route narrows access and breaches nothing. Roles are never compared ordinally (§1), so "minimum role Viewer" does not imply the Field Supervisor is included. **`/analysis/*` is granted to Owner, Admin, Analyst and Viewer.**

- Q: Comparison and dashboard figures must come only from approved data. What happens to a figure when an approved record is later edited or un-approved? → A: **The figure follows the two approved-edit policies already defined in `data-lifecycle.md` §6–§7.** Under `reopen_review` the record leaves `v_approved_*` immediately, so it stops contributing at the next recomputation and the figure is marked stale until then; under `allow_with_audit` it stays approved and keeps contributing, and the edit is audited. In neither case does a view mix pending data into an official figure: "A reviewer previewing the queue sees pending data in the queue screen only, never mixed into an official view."

- Q: A stale snapshot takes time to recompute. Does the view then fail, blank, or show old numbers? → A: **It shows the last computed numbers with their `as of` timestamp and a visible "recomputing" marker.** Blanking an executive dashboard because one price was approved a second ago is a worse outcome than a figure that is explicitly thirty seconds old, and an error is worse still. Principle VIII requires every background job to carry a visible status; the marker is that status surfaced on the figure.

- Q: The executive dashboard's "KPI set" is named in `implementation-plan.md` P3.1, `api-contracts.md` and traceability row 18, but **no document enumerates it**. → A: **A nine-KPI default set is specified here (FR-016), derived from the R1 dimensions that have approved data by Gate 3**, so the spec is testable rather than blocked. It is the one genuinely product-owned choice in this spec: it is listed in Assumptions for confirmation at `/speckit-clarify`, and changing which KPIs appear changes no requirement other than FR-016.

**Answered by the product owner in `/speckit-clarify`, same day.** These five supersede the matching entries in Assumptions, which now record a decision rather than a default.

- Q: Which headline numbers should the executive dashboard carry (FR-016)? → A: **The nine as specified in FR-016** — competitors tracked · approved records added in the period · our price index against the market · features where we lead · features where we lag · our share in the largest segment with an approved share · our approved locations against the tracked competitors' total · records awaiting review · data freshness. Each maps to a figure the comparison already computes, which is what makes FR-017's no-disagreement rule enforceable, and each covers an R1 dimension that will hold approved data by Gate 3, so none ships as a permanent empty state.

- Q: What can a user choose as the period that filters every figure — fixed calendar periods, or any date range they type? → A: **Fixed calendar periods only in R1: one calendar month, one calendar quarter, or one calendar year, resolved in the tenant's own timezone.** No free-form start and end date, and no rolling window. This keeps the set of distinct questions bounded, so a stored figure is reused often enough to meet SC-001 and SC-003; it matches the granularity the underlying shares, revenues and headcounts are reported at; and it makes two people's figures comparable by construction. Custom ranges belong with the R2 analytical dashboards, where trend charts make them worth their cost.

- Q: When someone asks a question nobody has asked before, so there is no stored figure yet, should they wait for it to be computed or see a screen that fills itself in? → A: **Wait briefly, then hand off.** The request computes inline for up to **5 seconds**; if it finishes, it returns real figures, and if it does not, it returns the screen in the same "computing, as of" state FR-026 already defines for a stale figure and completes in the background. This needs no new presentation state and no new response shape, it gives the better screen in the ordinary case — a cold computation over a 50,000-record tenant is expected well inside the bound — and it stops one pathological filter set from holding a request open.

- Q: How soon after a reviewer approves a record must every affected figure show the new value? → A: **Within 60 seconds, with the recomputation started by the approval itself.** The approving transaction only marks the affected figures stale, as FR-025 already requires, so approvals stay fast and a bulk approval cannot hold a long transaction; the recomputation follows outside it. The periodic sweep of FR-029 is demoted to a **backstop** for anything the approval path missed — it is not the mechanism. A reviewer who approves a price and then opens the dashboard sees their own change, which is what connects the review workflow to the figures instead of leaving them beside each other.

- Q: At most how many competitors may an analyst put into one comparison alongside our company? → A: **Ten**, as FR-012 already specifies — now confirmed rather than assumed. It reconciles the two numbers FB-006 gives, where the user stories compare three chosen competitors and the success criterion describes a tenant that *tracks* twenty: ten is real headroom above the typical three while keeping the feature matrix to at most eleven columns, readable in both reading directions. An eleventh competitor is **refused with the maximum stated**, never served slowly.

**Corrected after `/speckit-analyze`, same day.** One answer above could not stand as given, and the correction is recorded rather than quietly applied:

- Q: KPI 8 was confirmed as "records awaiting review". A record awaiting review is not approved, and Constitution Principle V says only approved records may feed a dashboard — so FR-016 and FR-018 could not both hold. → A: **Item 8 keeps its place and loses its number.** It becomes a way through to the review queue, carrying no count and no figure, shown only to Owner, Admin and Analyst. The pending count stays where it belongs and is already visible: spec `005`'s review queue, whose readers are exactly the roles permitted to see pending work. The dashboard therefore carries **no** non-approved figure (FR-016a), FR-018 needs no exemption, and the product intent — someone who can review work sees from the landing screen that there is work — survives intact. The two alternatives were rejected: dropping item 8 would discard a confirmed decision, and exempting it from FR-018 would reinterpret a MUST principle, which is not something a design note may do.

## Canonical terms

| Term | Meaning in this spec |
|---|---|
| **Comparison set** | Our company plus the competitor companies a user selects for one comparison. Always includes our company; it is the reference the other members are measured against |
| **Filter set** | The four shared filters — competitors, period, region, product category — plus the optional research-project filter. One filter set applies to every figure on the screen at once |
| **Period** | One calendar month, one calendar quarter or one calendar year, resolved in the tenant's timezone. R1 offers no free-form date range and no rolling window |
| **Figure** | One number, cell or row a user reads: a feature cell, a price index, a presence count, a share percentage, a KPI |
| **Snapshot** | A stored, precomputed aggregate for one tenant, one view and one filter set, carrying the time it was computed and whether it is still current |
| **Fresh / stale** | A snapshot is fresh while no record it consumed has changed since it was computed; it is stale from the moment one has |
| **Approved data** | Rows readable through the `v_approved_*` views — `review_state = 'approved'` and the owning company not archived |
| **Drill-through** | Moving from a figure to the list of approved records that produced it, read as the caller and subject to the caller's own permissions |
| **Presence** | The count of a company's approved store locations within the filtered region — a number, not a map |
| **Price index** | A company's average approved price for the filtered scope, expressed against the comparison set's average as 100 |

## Where this spec sits

Spec `010` is the first spec of Phase 3 and the first one that only **reads**. Everything it shows was created, reviewed and approved by earlier specs:

| It consumes | From |
|---|---|
| Tenancy, the five-value role enum, regions, `audit_log` | spec `001` (P0–P1) |
| Companies, products, features, prices, market shares, locations, `fx_rates` | spec `004` (P2.1) |
| `review_state`, the transition machine, **the `v_approved_*` views**, approved-edit policies | spec `005` (P2.2) |
| `research_projects` and the narrowing-only project filter | spec `009` (P2.8) |
| Queues, the job runner and visible job status | P0.1–P0.2 and spec `006` |

**Deliberately not in this specification.** Analytical dashboards — price-positioning detail, market-share and trend charts, and the locations map — are traceability row 19, **R2**. AI insights — SWOT and recommendations, the `analysis_insights` table, `/insights/*` and the `ai_insight` job — are row 21, **R2**. The positioning map and the gap and opportunity list were deferred by **D15**; their contract stays `draft`. The AI Assistant is spec `011`, reports and exports are spec `012`, platform administration is spec `013`, and hardening, accessibility and performance *gates* are spec `014` — though the performance *targets* this spec must already meet are stated in Success Criteria.

This spec also creates no new market dimension, no new review state and no new role.

## User Scenarios & Testing *(mandatory)*

User stories continue the project-wide sequence (spec `001` holds 1–6, spec `004` holds 7–8).

### User Story 9 - An analyst compares our company with chosen competitors (Priority: P1) 🎯 MVP

An analyst opens the comparison screen, picks three competitors, a period, a region and a product category, and reads one screen that places our company beside those three on feature coverage, price, share and store presence — with every figure stating the approved records behind it.

**Why this priority**: This is the product's reason to exist. Every dimension collected in P2 — products, features, prices, shares, locations — only becomes market intelligence at the moment it is placed side by side. Row 17 is R1 and Gate 3 cannot pass without it.

**Independent Test**: Seed one tenant with our company and four competitors, each with approved products, features, prices in two currencies, one market-share row and locations in two regions. Select three of the four competitors, a period covering the data, one region and one category. Confirm the screen returns our company plus exactly those three; that the feature matrix marks each company's coverage of each feature as held, not held, or not known; that prices appear in the tenant's base currency with a price index where our company's position against the set average is readable; that each competitor's presence count equals its approved locations in that region; and that the fourth competitor appears nowhere.

**Acceptance Scenarios**:

1. **Given** our company and four competitors with approved data, **When** the analyst selects three competitors, **Then** the comparison shows four columns — ours and the three chosen — and never the fourth competitor.
2. **Given** a feature our company holds and a competitor has no record for at all, **When** the analyst reads that cell, **Then** it reads "not known" and is visibly distinct from a competitor that is recorded as not holding the feature.
3. **Given** approved prices in SAR and USD and an `fx_rates` row for each, **When** the analyst reads the price comparison, **Then** every price is in the tenant's base currency, converted at the rate applicable to that price's own effective date.
4. **Given** a competitor whose average approved price is above the comparison set's average, **When** the analyst reads its price index, **Then** the index is above 100 and our company's index is shown on the same scale.
5. **Given** the region filter set to one region, **When** the analyst reads presence, **Then** each company's count equals its approved locations in that region and no location outside it is counted.
6. **Given** any figure on the screen, **When** the analyst asks what it is made of, **Then** the screen names the dimension, the period and the region used and the number of approved records behind it.
7. **Given** a comparison with no competitor selected, **When** the screen renders, **Then** it shows our company alone with an empty state naming "select at least one competitor" rather than an error.

---

### User Story 10 - An executive opens the app and reads where we stand (Priority: P1) 🎯 MVP

Anyone who may read the tenant's approved data lands on the executive dashboard and sees a fixed set of headline numbers — how many competitors are tracked, where our price sits against the market, where we lead and lag on features, our share, our presence, and how current the data is — each stating its period and each opening the view behind it. Those who may also review work get a way through to the review queue from the same screen.

**Why this priority**: Row 18 is R1 and the dashboard is the application's landing route (`frontend.md` §Routes: `/[locale]/app`). It is the first screen of every session and the one the pilot tenant judges the product by.

**Independent Test**: With the same seed, open the dashboard as an Owner, an Admin, an Analyst and a Viewer. Confirm the first three see all nine items and the **Viewer sees eight**, the review-queue affordance being absent and the grid reflowing with no gap; that every KPI carries the period it covers and an `as of` time; that each one opens the comparison or record list it was computed from; that **no item anywhere on the screen displays a count of non-approved records**; and that a Field Supervisor is refused the route. Then remove all approved prices and confirm the price KPIs show a named empty state instead of zero.

**Acceptance Scenarios**:

1. **Given** a tenant with approved data in every R1 dimension, **When** a Viewer opens the dashboard, **Then** the **eight** market KPIs of FR-016 render, each with its period and its `as of` time, and the review-queue affordance is absent (FR-016a). **When** an Analyst opens it, **Then** all nine items render and the ninth carries no count.
2. **Given** a KPI, **When** the user activates it, **Then** the comparison or approved-record list it was computed from opens with the dashboard's filter set already applied.
3. **Given** a tenant with no approved price in the period, **When** the dashboard renders, **Then** the price KPIs state that no approved price exists for the period and what is needed, and do not display `0` or `—` alone.
4. **Given** a Field Supervisor's session, **When** the dashboard route is requested, **Then** access is refused with the tenant's standard problem response and no aggregate is disclosed.
5. **Given** a tenant whose last computation is older than its data, **When** the dashboard renders, **Then the freshness KPI says so** and the recomputing marker is visible.

---

### User Story 11 - Nothing unapproved ever reaches a figure (Priority: P1) 🎯 MVP

Every number on both screens derives only from approved data, so a user can act on a figure without asking whether someone's unreviewed spreadsheet is inside it.

**Why this priority**: Principle V states it as a rule — "Only approved records MAY feed dashboards, comparison, reports, exports and AI retrieval, through the `v_approved_*` views" — and `data-lifecycle.md` §7 makes it a required test. It is also the one property of this spec that cannot be fixed after the pilot: a tenant that catches one pending row in an official figure stops trusting every figure.

**Independent Test**: Seed, alongside the approved data, one record per dimension in each of `draft`, `submitted`, `under_review`, `correction_requested`, `resubmitted` and `rejected`, plus one approved record on an archived company. Compute every figure on both screens and assert the count behind each one equals the approved, non-archived population exactly. Then flip one approved record to `reopen_review` and assert the figure drops it after recomputation and carries a staleness marker before it.

**Acceptance Scenarios**:

1. **Given** a pending record in every non-approved state in every dimension, **When** any figure is computed, **Then** none of them contributes and the record count behind each figure equals the approved population.
2. **Given** an approved record belonging to an archived company, **When** any figure is computed, **Then** it does not contribute.
3. **Given** an approved record edited under the `reopen_review` policy, **When** the figure is next computed, **Then** the record no longer contributes, and until that computation the figure is marked stale.
4. **Given** an approved record edited under the `allow_with_audit` policy, **When** the figure is next computed, **Then** the record still contributes and the edit is in the audit trail.
5. **Given** a tenant-A session and a tenant-B identifier on any analysis route, **When** the request is made, **Then** it is refused and no tenant-B figure, count or snapshot is disclosed.

---

### User Story 12 - An approval shows up in the numbers without anyone asking (Priority: P2)

A reviewer approves a price. The analyst who was looking at the comparison a moment ago does not have to know that a cache exists: the figure marks itself as recomputing and settles on the new value shortly after, and nobody clears anything by hand.

**Why this priority**: P3.1 names "snapshot invalidation on approval" as the work. Without it the dashboard is a stale report and the ≤ 2 s target would be met by showing wrong numbers quickly — the worst of both. It is P2 rather than P1 because the two screens are demonstrable from live aggregation before invalidation exists; they are not *trustworthy* until it does.

**Independent Test**: Compute a figure, record its value and `as of` time. Approve one contributing record. Assert the matching snapshots are marked stale in the same transaction as the approval; that the figure continues to answer, with the old value, the old `as of` time and a recomputing marker; that recomputation produces the new value; and that approving the same record twice, or recomputing twice, yields one result and no double counting.

**Acceptance Scenarios**:

1. **Given** a fresh snapshot behind a figure, **When** a record that figure consumed is approved, **Then** every snapshot consuming that record is stale when the approving transaction commits, and snapshots that did not consume it are untouched.
2. **Given** a stale snapshot, **When** the figure is requested, **Then** it answers with the last computed value, its original `as of` time and a visible recomputing marker — not an error and not a blank.
3. **Given** a stale snapshot, **When** recomputation completes, **Then** the figure returns the new value with a new `as of` time and the marker clears.
4. **Given** the same recomputation delivered twice, **When** both run, **Then** the stored aggregate is identical to one run and no figure is double counted.
5. **Given** a recomputation that fails its allowed attempts, **When** the figure is requested, **Then** it still answers with the last computed value, the staleness is still visible, and the failure is visible as a job status with its error.
6. **Given** two records approved concurrently that feed the same snapshot, **When** both commit, **Then** the snapshot is stale once, recomputes once, and reflects both.
7. **Given** a snapshot no request has read for the retention window, **When** the periodic sweep runs, **Then** it is removed and the next request for that filter set recomputes it.

---

### User Story 13 - One filter set, honestly applied (Priority: P2)

The four filters apply to everything on the screen at once, a research project can only ever narrow what is shown, and the screen states which filters produced the numbers — so two people reading the same figure are reading the same question.

**Why this priority**: FB-006 requires it ("filters apply to all views"), and **D25** makes the project filter a correctness and security matter: a project may narrow, never widen, and no access decision consults project membership. A half-applied filter set is a silently wrong number, which is worse than a missing feature.

**Independent Test**: Set each filter in turn and assert every figure on the screen changes consistently with it and that none ignores it. Attach a project containing two of five competitors, apply the project filter, and assert the comparison narrows to those two; then add a user to that project and assert their access is unchanged; then request an unfiltered view and assert it is not served from the project-filtered snapshot.

**Acceptance Scenarios**:

1. **Given** a filter set, **When** any one filter changes, **Then** every figure on the screen recomputes under the new set and the screen states the set it used.
2. **Given** a project containing a subset of the tenant's companies, **When** the project filter is applied, **Then** the comparison set narrows to that subset and can never include a company the caller could not already see.
3. **Given** a user added to a project, **When** their permissions are tested, **Then** nothing they can read, write or approve has changed.
4. **Given** a snapshot computed under a project filter, **When** a request arrives with no project filter, **Then** the project-filtered snapshot is not served and the unfiltered figure is computed on its own.
5. **Given** a region filter naming a region with child regions, **When** figures are computed, **Then** data in the descendant regions is included, consistent with the region tree of spec `001`.

---

### User Story 14 - Both screens read correctly in Arabic and in the dark (Priority: P3)

An Arabic-speaking executive opens the dashboard in the default dark theme and reads the same screen an English-speaking analyst reads in light: mirrored layout, Arabic labels, locale-formatted numbers, currencies and dates, and nothing clipped or overlapping.

**Why this priority**: Principle IV requires it of "charts, maps, tables, emails and PDF exports", and **D47** makes dark the default. It is P3 only because it is verified after the figures are correct; it is not optional, and Gate 3 includes the Arabic QA sweep.

**Independent Test**: Render both screens in the four combinations — English/light, English/dark, Arabic/light, Arabic/dark. Assert every string comes from a translation file, that the layout mirrors without per-component overrides, that chart axes and table columns run in the reading direction, that numbers, currencies and dates are locale-formatted, and that no label is clipped or overlapping at the supported widths.

**Acceptance Scenarios**:

1. **Given** the Arabic locale, **When** either screen renders, **Then** the layout is mirrored, every label is Arabic from a translation file, and axis and column order follow the reading direction.
2. **Given** either theme, **When** either screen renders, **Then** every colour comes from the design tokens and the screen is legible in both, with no hard-coded colour.
3. **Given** a currency figure, **When** it renders in either locale, **Then** the amount, the currency and any date are formatted by the locale-aware helpers, not by string concatenation.
4. **Given** a figure with no data, **When** either screen renders in either locale, **Then** the empty state names the dimension and what is needed, in that locale.

---

### Edge Cases

- **No competitor selected**, or a comparison set of our company alone: an empty state naming what to select, not an error and not a one-column table pretending to be a comparison.
- **A selected competitor with no approved data at all**: it keeps its column, every cell reads "not known", and the screen says the competitor has no approved records in the filter set.
- **Only our company has data**: every index and share is reported against a set of one, or suppressed with a named reason — never computed against a zero denominator.
- **A competitor archived while a comparison is open**: the next computation drops it and the screen says so; the figure is not silently reduced.
- **A feature recorded for one company and absent for another**: absence of a record is "not known"; only a record stating the feature is not held reads as "does not hold".
- **A price in a currency with no applicable `fx_rates` row** for its effective date: the price is excluded from base-currency figures and counted in a named "unconvertible" count, so the figure never silently drops money.
- **A retroactively changed FX rate**: every base-currency figure that consumed the old rate is stale, exactly as if a price had changed.
- **A period with no approved data**, or a period boundary straddling the tenant's timezone: the period is reported as the tenant's own period, and an empty period is an empty state.
- **A region filter naming a region with no locations**: presence is zero with a named reason, distinct from "not known".
- **Twenty competitors selected at once**: refused, with the maximum of ten stated in the refusal, so the analyst knows what to change. Never served slowly, and never silently truncated to the first ten.
- **A snapshot computed, then the tenant suspended**: no figure is served to a suspended tenant, and the snapshot is not recomputed while suspension lasts.
- **Two approvals, one snapshot, same instant**: one staleness, one recomputation, both records reflected.
- **A recomputation dead-lettered after its attempts**: the figure still answers from the last computed value, and the failure is visible with its error.
- **A filter set nobody has ever requested**: computed on first request. It may exceed the repeat-reading target of SC-003 but not the 5-second inline bound of FR-030; past that bound the user gets the "computing" state rather than a held-open request.
- **A record approved, then immediately un-approved** under `reopen_review`: the figure converges on the record's final state, not on the order the two invalidations arrived in.

## Requirements *(mandatory)*

### Functional Requirements

**Comparison (traceability row 17)**

- **FR-001**: The system MUST produce one comparison for a comparison set of our company plus one or more selected competitors, always including our company as the reference.
- **FR-002**: The system MUST apply one filter set — competitors, period, region, product category, and optionally a research project — to every figure in the comparison simultaneously, and MUST state on the screen which filter set produced the figures.
- **FR-002a**: The system MUST offer as the period exactly one calendar month, one calendar quarter or one calendar year, resolved in the tenant's timezone, and MUST NOT accept a free-form date range or a rolling window in R1. A period is always a whole calendar period, so two readers of the same period read the same question.
- **FR-003**: The system MUST present feature coverage as a matrix of features against companies, where each cell is exactly one of **holds**, **does not hold**, or **not known**, and MUST distinguish "not known" (no approved record) from "does not hold" (an approved record stating absence).
- **FR-004**: The system MUST mark, for each feature, whether our company leads or lags the rest of the comparison set.
- **FR-005**: The system MUST present, per product or product category in the filter, the minimum, average and maximum approved price for each company in the comparison set.
- **FR-006**: The system MUST express every monetary figure in the tenant's base currency, converted from the record's original currency using the rate applicable to that record's own effective date (**D5**), and MUST report separately the count of approved records it could not convert for want of an applicable rate.
- **FR-007**: The system MUST present each company's price index against the comparison set's average price, on a scale where the set average is 100.
- **FR-008**: The system MUST present each company's approved market share for the filtered period and segment where such a record exists, and MUST show no share where none is approved rather than inferring one.
- **FR-009**: The system MUST present each company's **presence** as the count of its approved locations within the filtered region and its descendant regions. Presence in R1 is a count; the locations **map** is out of scope (row 19, R2).
- **FR-010**: The system MUST state, for every figure, the **number of approved records behind it**, and that number MUST equal the number of records a drill-through from that figure returns. (The filter set that produced the figures is FR-002's obligation and is not restated here.)
- **FR-011**: Users MUST be able to drill through from any figure to the list of approved records that produced it, and that list MUST be read with the caller's own permissions, never widened for the sake of the drill-through.
- **FR-012**: The system MUST limit a single comparison to at most ten competitors, and MUST refuse a larger request with a stated maximum rather than serving it slowly.
- **FR-013**: The system MUST show, for every figure with no approved data in the filter set, an empty state naming **the dimension that is empty and the action that would populate it** — for example "no approved price in this period; approve a price list to see your index" — instead of a zero, a dash or a blank panel. A genuine zero MUST render as zero and MUST NOT be shown as an empty state.

**Executive dashboard (traceability row 18)**

- **FR-014**: The system MUST serve the executive dashboard as the application's landing view for every role permitted to read the tenant's approved data.
- **FR-015**: The system MUST show each KPI with the period it covers, the time it was computed, and a way to open the view or record list it was computed from, carrying the dashboard's filter set.
- **FR-016**: The system MUST present this KPI set: (1) competitors tracked; (2) approved records added in the period; (3) our price index against the market average; (4) features where we lead; (5) features where we lag; (6) our market share in the largest segment for which a share is approved; (7) our approved locations against the tracked competitors' total; (8) **a way through to the review queue** — an affordance, carrying **no count and no figure**, shown only to the roles that may open that queue; (9) data freshness — the age of the oldest figure on the screen. *(Confirmed by the product owner, 2026-12-09. The set is fixed for R1: every one of the nine must render, and no tenth is added without a contract change. Item 8's **form** was corrected on the same day — see Clarifications — because a count of records awaiting review is a count of non-approved records, which Principle V forbids a dashboard from carrying.)* **Replaced for R2 by spec `015` FR-072 and FR-073 (24 December 2026):** the dashboard shows the market figures of spec `015`; the features and market share stay on the comparison.
- **FR-016a** *(for the dashboard, replaced on 24 December 2026 by D71, ADR 0019)*: The system MUST NOT display any count, total or other figure derived from non-approved records anywhere on either screen. FR-016's item 8 is therefore a navigation affordance and not a number: the review queue itself — spec `005`'s screen, whose readers are already the roles permitted to see pending work — remains the only place a pending count appears. Item 8 MUST be shown only to Owner, Admin and Analyst, because `roles-and-permissions.md` §2 rule 3 makes non-approved records invisible to a Viewer, and a **Viewer's dashboard is complete at eight items** — no gap, no placeholder, no disabled tile.
- **FR-017**: The system MUST compute every KPI from approved data under the same rules as the comparison, so a KPI and the comparison figure behind it can never disagree.

**Approved-only integrity**

- **FR-018**: The system MUST derive every figure solely from approved, non-archived data, through the approved views of spec `005`. No figure may be computed from a record in `draft`, `submitted`, `under_review`, `correction_requested`, `resubmitted` or `rejected`, by any code path (**Principle V**, **D27**).
- **FR-019**: The system MUST stop counting a record that leaves the approved state — including an approved record edited under the `reopen_review` policy — from its next computation onward, and MUST mark the affected figures stale until that computation.
- **FR-020**: The system MUST keep counting an approved record edited under the `allow_with_audit` policy, the edit being audited by spec `005`.
- **FR-021**: The system MUST NOT disclose any figure, record count, snapshot or filter set belonging to another tenant on any analysis route, and MUST NOT serve any figure for a suspended tenant (**Principle I**).
- **FR-022**: The system MUST restrict the analysis views to Owner, Admin, Analyst and Viewer. A Field Supervisor MUST be refused, because a tenant-wide aggregate cannot be narrowed to an assigned scope (**ADR 0002**; see Clarifications).

**Snapshots and invalidation (P3.1)**

- **FR-023**: The system MUST store each computed aggregate as a snapshot identified by tenant, view and filter set, carrying the time it was computed and whether it is current.
- **FR-024**: The system MUST serve a figure from its snapshot while that snapshot is fresh.
- **FR-025**: The system MUST mark every snapshot that consumed a record as stale in the same transaction that approves, un-approves, edits-away-from-approved or deletes that record, and MUST leave snapshots that did not consume it untouched.
- **FR-026**: The system MUST answer every request in exactly one of three states, and MUST make that state explicit rather than leaving it to be inferred from a missing field. **Fresh**: no consumed record has changed, and the figures are final. **Stale**: a consumed record has changed and a recomputation is under way — the system MUST return the **last computed values** and the time they were computed, with a visible indication that it is recomputing; never a blank and never an error. **Computing**: there is no prior figure at all — the system MUST say so and present no figures as final. Neither `stale` nor `computing` is an error state.
- **FR-027**: The system MUST recompute stale snapshots without a user asking, and the recomputation MUST be started by the event that made them stale — the approval, un-approval, approved-edit or deletion — outside the transaction that performed it, so that the originating transaction stays short. Recomputation MUST be idempotent, so a repeated delivery produces the same stored aggregate and no double counting.
- **FR-028**: The system MUST surface a failed recomputation as a visible job status with its error, and MUST keep serving the last computed values while it fails (**Principle VIII**).
- **FR-029**: The system MUST periodically recompute stale snapshots that FR-027's event-driven path did not already recompute — a **backstop**, not the primary mechanism — and MUST remove snapshots unread for the retention window so that an unbounded set of filter sets cannot accumulate.
- **FR-030**: The system MUST compute a snapshot on first request for a filter set that has none, computing inline for up to **5 seconds**. If the computation completes within that bound the request MUST return the computed figures; if it does not, the request MUST return the view in the **computing** state FR-026 defines, and the computation MUST complete in the background. No request may be held open beyond the bound.
- **FR-031**: The system MUST protect snapshots with the same tenant isolation as every other tenant table — read, insert, update and delete each governed, and no cross-tenant read possible (**Principle I**).
- **FR-032**: The system MUST record a snapshot's research project where one filtered it, and MUST NOT serve a project-filtered snapshot to a request without that project filter, or the reverse.
- **FR-033**: The system MUST treat the research-project filter as narrowing only: it may reduce the comparison set, it may never add a company the caller could not already see, and no access decision may consult project membership (**D25**).

**Bilingual, directional and themed presentation**

- **FR-034**: The system MUST render both screens correctly in English and Arabic, in both reading directions, with every string from a translation file and every number, currency and date formatted by locale-aware helpers (**Principle IV**).
- **FR-035**: The system MUST render both screens in the dark theme by default and in the light theme, taking every colour from the design tokens (**D47**).
- **FR-036**: The system MUST order chart axes, table columns and comparison columns in the reading direction of the active locale.

**Trail**

- **FR-037**: The system MUST write an audit entry for each export or drill-through disclosure of approved data initiated from these screens, consistent with spec `001`'s audit rules, and MUST NOT write an audit entry for an ordinary figure read.

### Key Entities

- **Analysis snapshot**: a precomputed aggregate for one tenant, one view and one filter set. Attributes: the view it serves, the filter set that identifies it, the aggregate values, the optional research project, the time it was computed, whether it is current, and the record population it consumed. Tenant-scoped; nullable project reference (`database.md` §5).
- **Filter set**: the identity of a question — competitors, period, region, product category, optional project. Two requests with the same filter set must read the same figures.
- **KPI**: one headline number on the dashboard, with its period, its computation time, and the view it opens.
- **Feature coverage cell**: one company's relationship to one feature — holds, does not hold, or not known — and the approved records behind it.
- **Price index**: a company's average approved base-currency price against the comparison set's average, with the count of records included and the count unconvertible.
- **Presence count**: a company's approved locations within a region and its descendants.
- **Staleness marker**: the fact that a figure's inputs changed after it was computed, with the time it was computed, carried to the user.

Entities this spec reads but does not define: companies, products, features, prices, market shares, locations and `fx_rates` (spec `004`); `review_state`, the transition log and the approved views (spec `005`); regions, memberships, roles and `audit_log` (spec `001`); research projects (spec `009`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The executive dashboard is readable in **under 2 seconds** for a tenant with 20 competitors and 50,000 approved records (FB-006; traceability row 18).
- **SC-002**: A comparison of our company and five competitors is readable in **under 2 seconds** at the same data volume.
- **SC-003**: **95%** of repeat readings of an unchanged question — the same filter set, with no contributing record changed since — answer in **under 1 second**.
- **SC-004**: Approved-record counts are correct at **two levels**, because `record_counts` reports a comparison-set total while a drill-through is per-company (amended 2026-12-12 under **C16**; the single-level wording it replaced was unsatisfiable by construction). **(1) Roll-up** — each `record_counts` value equals the **sum** of the per-company counts the same response reports for that dimension. **(2) Drill-through** — each company's own count equals the number of rows the drill-through returns for that company, fetched as the caller. Both hold for **100%** of the dimensions that carry a per-company count: `prices` (`records`) and `presence` (`locations`). `features`, `market_share` and `companies` carry no per-company count, and `companies` is not a drill-through dimension, so the identity does not reach them until such a count is added.
- **SC-005**: **Zero** non-approved and zero archived-company records contribute to any figure, asserted with a seeded record in every non-approved state present in every dimension.
- **SC-006**: An approval is reflected in every affected figure within **60 seconds**, with no manual action and no more than one user-initiated refresh.
- **SC-007**: **Zero** cross-tenant disclosures across every analysis route, asserted by the generated cross-tenant sweep; and zero figures served to a suspended tenant.
- **SC-008**: Both screens pass review in all four combinations of **English/Arabic** and **dark/light** with **zero** clipped, overlapping or untranslated labels and zero hard-coded colours.
- **SC-009**: An analyst reaches a three-competitor comparison from the landing view in **three interactions or fewer**.
- **SC-010**: **Every** view with insufficient data shows an empty state naming the dimension and what is needed — **zero** blank panels and zero bare zeros standing in for missing data.
- **SC-011**: Repeating the same computation changes **no** figure's value, and a computation that fails every allowed attempt leaves **100%** of figures still readable at their last known values.
- **SC-012**: Adding a user to a research project changes **nothing** they can read, write or approve.
- **SC-013**: A question asked for the first time, at the 20-competitor / 50,000-record volume, returns computed figures within **5 seconds**; **zero** requests are held open longer than that, and **100%** of those that exceed it return the "computing" state instead.

## Assumptions

1. ~~Assumption~~ **Decided, 2026-12-09**: the nine-KPI set of FR-016 is **confirmed by the product owner** and is fixed for R1. It is no longer an assumption. It remains derived from the R1 dimensions that will hold approved data by Gate 3, and each KPI maps to a comparison figure so FR-017 holds.
2. ~~Assumption~~ **Decided, 2026-12-09**: ten competitors is the per-comparison maximum (FR-012), confirmed by the product owner. FB-006's user stories say "3 chosen competitors" while its success criterion says a tenant with 20 competitors; ten reconciles the two — a readable screen, with the tenant's full roster still trackable.
3. ~~Assumption~~ **Decided, 2026-12-09**: sixty seconds is the freshness target (SC-006) for an approval reaching every affected figure, and the recomputation is **started by the approval**, not by the sweep (FR-027, FR-029). No document of record stated a target; this one is now the spec's.
4. **Thirty days is the snapshot retention window** (FR-029), matching the export-expiry window already in `database.md` §7 rather than introducing a second number.
5. **Field Supervisors have no access to these two views in R1** (FR-022), on the reasoning in Clarifications. If the product owner wants them to have a scope-narrowed dashboard, that is a per-assignment aggregate and a separate R2 requirement, not a widening of this spec.
6. **Store presence is a count in R1 and a map in R2** (FR-009), splitting FB-006's P1 branch-map story along the R1/R2 line that traceability row 19 draws.
7. **Price comparison is per product and per product category**, the two groupings FB-006 names. Price-positioning *detail* as its own screen is row 19, R2.
8. **A snapshot is not a security boundary.** It is an aggregate of data every permitted reader of that tenant may already read; this is why FR-022 narrows the audience instead of narrowing the snapshot.
9. **Both screens are desktop-first**, readable on a tablet, per `frontend.md` §Breakpoints: "Charts are not usefully legible at phone width."
10. **The approved views, the transition machine and the two approved-edit policies exist before this spec is implemented**, delivered by spec `005` in P2.2. This spec adds no review behaviour of its own.
11. **Aggregation runs inside the database and precomputation inside the job runner**, per `backend.md` §2 — "Aggregations that need more are precomputed by the worker into `analysis_snapshots`" — and §5's `compute_analysis` job on the `q_analysis` queue. No new infrastructure is introduced (**Principle VII**).
12. **No new AI call is made by this spec.** The AI-generated views of FB-006 — SWOT, recommendations — are row 21, R2.

## Dependencies

| Depends on | For | Status at P3 start |
|---|---|---|
| Spec `001` (P0–P1) | tenancy, roles, regions and the region tree, `audit_log` | Delivered; migrations `0001`–`0014` published |
| Spec `004` (P2.1) | companies, products, features, prices, market shares, locations, `fx_rates` | Specified; implemented in P2 |
| Spec `005` (P2.2) | `v_approved_*` views, the transition machine, the two approved-edit policies | Specified in P2; **this spec cannot be implemented before it** |
| Spec `009` (P2.8) | `research_projects` and the narrowing-only project filter | P2 |
| P0.1–P0.2, spec `006` | the job runner, the `q_analysis` queue, visible job status | P0 and P2 |
| Design tokens (P0.7, **D47**) | both themes, EN/AR type scale | Delivered in P0 |

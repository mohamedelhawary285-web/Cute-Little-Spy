# Feature Specification: R2 Scope — MVP Completion

**Feature Branch**: `015-r2-scope`

**Created**: 2026-12-14

**Status**: Draft

**Input**: User description: "docs/implementation-plan.md — create a specification for phase 4 only"

**Phase**: P4 — MVP completion (Sun 7 Feb → Thu 18 Mar 2027, 30 working days; **Gate 4 is R2**, Thu 18 Mar 2027)

**Requirements source**: `implementation-plan.md` §5 P4 · `roadmap.md` §2 (R2 list) and §3 (P4 entry and exit) · **Traceability rows 8, 9, 12, 19, 21, 22, 24, 29** and the D15 items · FB-003, FB-006, FB-008, FB-009, FB-012, FB-014 · **Spec order**: fifteenth of fifteen (`implementation-plan.md` §7)

**Governing decisions**: D15, D25, D26, D31, D32, D46, D47 · ADR 0001, ADR 0003, ADR 0008 · actions A11 (scheduled reports), A22 (holiday calendar) · Constitution 1.5.0 Principles I, III, IV, V, VII, VIII, X

## Scope statement

R2 adds no new product requirement. It completes the requirements that ADR 0008 and D15 moved
out of R1. Each one already has an approved tier in `traceability.md`. Its database schema, API
or both ship in R1 under specs `002`–`014`. What R2 adds is the user-facing surface and the
analytical and AI depth:

| # | R2 item | Source | Story |
|---|---|---|---|
| 1 | Pilot feedback must-fix list | `roadmap.md` §3 P4 | US1 |
| 2 | Analytical dashboards: price-positioning detail, market share and trend charts, branch locations map | row 19 | US2 |
| 3 | Positioning map and gap-and-opportunity list | D15, row 19 | US3 |
| 4 | AI insights: SWOT and positioning recommendations | row 21 | US4 |
| 5 | Sales and estimated revenue UI | row 8 | US5 |
| 6 | Marketing campaigns and promotions module UI | row 9 | US5 |
| 7 | Research project workspace | row 12 | US6 |
| 8 | Report builder | row 22 | US7 |
| 9 | Record history viewer, ownership transfer, monthly usage page | D15 | US8 |
| 10 | Per-purpose AI provider tuning and monthly AI usage detail | row 29 | US9 |
| 11 | Scheduled reports: **decision recorded**; built only if A11 says so | row 24, A11 | US10 |

**No AI provider is added in R2.** All three selected providers ship in R1 (D26, D46). R2 adds
tuning and reporting depth, not provider coverage.

`implementation-plan.md` §7 says this spec is **split into child specs at Gate 3**. Each user story
below is written to be one such child, or a clean part of one.

## Clarifications

### Session 2026-12-14

Answered by the product owner. Each answer confirms the default the first draft took, so these
record decisions rather than defaults.

- Q: What should the R2 spec assume about scheduled reports, whose decision (A11) is due at Gate 2 on Thu 21 Jan 2027? → A: **Keep US10 conditional.** A11 is decided at Gate 2 as planned. R2 is planned and sized without US10, and US10 is added to P4 only if A11 says "build in R2".
- Q: Who may read saved AI insights? → A: **Owner, Admin, Analyst and Viewer.** Generating and editing stay with Owner, Admin and Analyst. Field Supervisors have no access. The draft contract entry that gives reading a minimum role of Analyst is updated to match when US4 is planned.
- Q: What counts as a gap in the gap-and-opportunity list? → A: **A feature, segment, price band or region where at most one tracked competitor has approved presence**, ranked first by competitors absent, then open opportunities (our company also absent) above positions we already hold. There is no tenant-configurable threshold.
- Q: Who controls per-purpose AI provider tuning? → A: **The Platform Super Admin only**, through per-purpose metrics, an evaluation trial, apply and revert. Tenant AI control stays exactly as in R1, with no per-purpose preference.

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Pilot must-fix list is closed before R2 (Priority: P1)

The pilot tenant has used R1 since the customer pilot began on Sun 7 Feb 2027. The product owner
triages its feedback into a **must-fix list**. Each item is closed before any other R2 work is
declared complete, and Gate 4 cannot pass while one stays open.

**Why this priority**: The P4 phase definition puts pilot feedback first, and the Gate 4 exit
criterion names the must-fix list explicitly. A defect a paying pilot has already hit outranks a
feature they have not asked for yet.

**Independent Test**: Can be tested on its own by reviewing the must-fix register at Gate 4. Every
entry is either closed with evidence or moved out of must-fix by a recorded product-owner decision.

**Acceptance Scenarios**:

1. **Given** pilot feedback received during P4, **When** the product owner triages it, **Then** each item is recorded with a classification (must-fix, R2 candidate, R3, rejected), a date and the person who classified it.
2. **Given** a must-fix item, **When** it is closed, **Then** the closure names the change that fixed it and a test that fails without that change.
3. **Given** an open must-fix item on Gate 4 day, **When** the gate is assessed, **Then** Gate 4 does not pass.

---

### User Story 2 — Analytical dashboards (Priority: P1)

An Analyst or Viewer opens dedicated analytical views: price-positioning detail, market share and
trend charts, and a map of our branches against competitor branches. Every view shares one set of
filters (competitors, period, region, product category) and uses approved data only. Each view
says which data it uses and links to the underlying records.

**Why this priority**: These are the views that turn R1's comparison into an explanation of the
market position. FB-006 makes the branch map a P1 story, and spec `010` deferred its map rendering
to R2.

**Independent Test**: Load a tenant with approved prices, shares, revenues, headcounts and
locations for our company and three competitors. Each view must show figures that match a
hand-computed expectation, in English and Arabic, and each figure must drill through to its
records.

**Acceptance Scenarios**:

1. **Given** approved prices for our company and selected competitors, **When** an Analyst opens price positioning for a product category, **Then** they see each company's minimum, average and maximum price and its price index against the market average, all in the tenant's base currency.
2. **Given** approved market shares and revenues across several periods, **When** a Viewer opens market share and trends, **Then** they see share by segment and period, plus trend lines for revenue, headcount, rating and price over the chosen range.
3. **Given** approved locations for our company and competitors, **When** an Analyst opens the branch map, **Then** each branch appears on the map in its company's style, a density layer can be shown, and each of our branches shows the distance to its nearest competitor branch.
4. **Given** any analytical view in Arabic, **When** it renders, **Then** axes, legends, labels, numbers and map controls follow right-to-left layout and locale formatting.
5. **Given** a record that is not approved (draft, submitted, under review, rejected), **When** any analytical view is computed, **Then** that record contributes nothing to it.
6. **Given** a filter set that matches no approved data, **When** a view loads, **Then** an empty state explains which data the view needs and how to add it.
7. **Given** a Field Supervisor, **When** they request any analytical view, **Then** access is refused.

---

### User Story 3 — Positioning map and gap-and-opportunity list (Priority: P2)

An Analyst plots companies on two axes they choose, such as price index against feature coverage,
or rating against branch count. They also see a ranked list of gaps: features, segments, price
bands or regions where competitors are weak or absent.

**Why this priority**: D15 deferred both items to protect the R1 date. Both build on US2's
aggregates, so they come after it.

**Independent Test**: With a seeded tenant whose gaps are known, the positioning map places each
company at its hand-computed coordinates, and the gap list returns the seeded gaps in the
documented order.

**Acceptance Scenarios**:

1. **Given** the list of available axis metrics, **When** an Analyst picks two different metrics, **Then** each selected company appears as one point at its approved value on each axis, labelled with its name.
2. **Given** a company with no approved value for a chosen metric, **When** the map renders, **Then** that company is listed as "not plotted — missing data" rather than placed at zero.
3. **Given** approved data, **When** the gap list is computed, **Then** each gap shows its type, the competitors present and absent, our own position, and why it ranked where it did.

---

### User Story 4 — AI insights: SWOT and positioning recommendations (Priority: P1)

An Analyst asks the AI to draft a SWOT for our company, or a written summary of our market
position with three to five recommended moves. The draft is generated from aggregated approved
facts. Every statement cites the records behind it, and the draft is labelled AI-generated. The
Analyst edits and saves it, and the edited version is marked as human-edited.

**Why this priority**: This is the AI value a pilot customer cannot get from the R1 comparison
alone. Its safety rules — approved-only input, citations, labelling, retrieval as the caller — are
already proven in R1 by the assistant (spec `011`).

**Independent Test**: Generate a SWOT on a seeded tenant. Every citation must resolve to an
approved record the caller can open. The draft must be labelled AI-generated. An edit must be
saved and marked human-edited. Turning off the tenant's external AI processing must disable
generation with an explanatory message.

**Acceptance Scenarios**:

1. **Given** approved data for our company and competitors, **When** an Analyst generates a SWOT, **Then** the draft has the four sections, and every item carries at least one citation that opens an approved record.
2. **Given** a generated recommendation set, **When** it is shown, **Then** it contains three to five recommended moves, each citing the data behind it, and the whole insight is labelled AI-generated.
3. **Given** a saved insight, **When** an Analyst edits and saves it, **Then** it is marked human-edited, the AI-generated original is kept, and the edit is attributed to the editor with a timestamp.
4. **Given** a tenant with external AI processing turned off, or over its monthly AI cap, **When** an Analyst tries to generate an insight, **Then** generation is refused with a message that names the reason. Nothing is generated by a cheaper or local model instead.
5. **Given** an item in an insight whose citation can no longer be opened (the record was un-approved, deleted or archived), **When** the insight is viewed, **Then** that item is flagged as having a stale source.
6. **Given** a Viewer, **When** they open saved insights, **Then** they can read them but cannot generate or edit them.

---

### User Story 5 — Sales, revenue, campaigns and promotions screens (Priority: P1)

On a competitor's detail page and on our company profile, an Analyst sees a **sales** tab and a
**campaigns** tab. The sales tab separates **reported revenue** from **estimated sales**, and
shows the source of each. The campaigns tab lists campaigns, promotions and marketing messaging
by period. Each promotion is linked to its product and dates. A cross-company view shows which
promotions overlap in time.

**Why this priority**: These dimensions are captured in R1, through uploads, AI extraction and
field observations, but cannot be browsed. Without these screens the data exists but is not
usable.

**Independent Test**: Seed approved revenue, sales estimates, campaigns and promotions. Each tab
must list them correctly, keep reported and estimated figures visually distinct, and the overlap
view must show exactly the seeded overlapping promotions.

**Acceptance Scenarios**:

1. **Given** approved reported revenue and approved sales estimates for one company, **When** an Analyst opens its sales tab, **Then** reported and estimated figures appear in separate, labelled series, each figure showing its source and period.
2. **Given** a promotion, **When** it is shown, **Then** it names its product, start date, end date and mechanics.
3. **Given** promotions from several companies, **When** an Analyst opens the overlap view for a date range, **Then** the promotions active in that range are shown together, grouped by product or category.
4. **Given** a new sales, revenue, campaign or promotion record entered from these screens, **When** it is saved, **Then** it enters review like every other record and appears in no analytical view until it is approved.

---

### User Story 6 — Research project workspace (Priority: P2)

An Analyst opens a project and sees everything attached to it in one place: competitors, uploads,
store visits, observations, analyses, insights, AI conversations and reports. A Company Admin adds
and removes project members, each with a project role of lead, contributor or reader. A finished
project can be archived and later restored.

**Why this priority**: R1 ships projects as a filter and an attach control. The workspace makes
them a place to work, but nothing in it changes who may see what.

**Independent Test**: Attach mixed items to a project. Open the workspace as each role: each sees
exactly the attached items they could already see without the project. Adding a Viewer as a
project lead grants that Viewer nothing new.

**Acceptance Scenarios**:

1. **Given** a project with attached items, **When** a user opens its workspace, **Then** they see the attached items **they may already see**, grouped by kind, each linking to its own page.
2. **Given** a Field Supervisor opening a project, **When** the workspace lists visits and observations, **Then** only those within their assigned scope appear.
3. **Given** a Company Admin, **When** they add a member with a project role, **Then** that member's permissions everywhere in the tenant are unchanged.
4. **Given** an archived project, **When** a user opens the default project list, **Then** it is hidden, its data is unchanged, and an Analyst can restore it.
5. **Given** a project being deleted, **When** deletion completes, **Then** no attached item is deleted; each simply belongs to no project.

---

### User Story 7 — Report builder (Priority: P2)

An Analyst composes a custom report. They choose which sections to include from the available
views (comparison, executive figures, analytical views, positioning map, gap list, insights, field
activity), the filters, an optional project and a language. They save it as a definition.
Regenerating the definition produces an up-to-date PDF from the current approved data.

**Why this priority**: R1 ships one fixed report. The builder makes reports fit each customer's
needs. It depends on US2–US4 for most of its sections.

**Independent Test**: Build a report with three sections in Arabic and generate it. Approve a new
record that affects one section and regenerate. The second document must reflect the new record,
and both must be right-to-left with a sources appendix.

**Acceptance Scenarios**:

1. **Given** the builder, **When** an Analyst selects sections, orders them, sets filters, a project and a language, and saves, **Then** a report definition is stored and listed under reports.
2. **Given** a saved definition, **When** anyone allowed to export regenerates it, **Then** the document is produced in the background, the requester is told when it is ready, and it appears in the exports list for 30 days.
3. **Given** a generated report, **When** it is opened, **Then** it has a cover, the filters used, the selected sections in the chosen order, and an appendix listing the sources behind its figures.
4. **Given** a section that has no approved data for the chosen filters, **When** the report is generated, **Then** the section states that no data was available instead of being omitted silently.
5. **Given** a Viewer, **When** they open reports, **Then** they can regenerate and export a saved report but cannot create or edit a definition.

---

### User Story 8 — Record history, ownership transfer and monthly usage page (Priority: P2)

These are the three administrative items D15 deferred:

- **Record history.** An Analyst opens the change history of any market record: every change,
  with who made it, when, the values before and after, and the review transitions in between.
- **Ownership transfer.** A Company Owner transfers ownership to another active member, with an
  explicit confirmation.
- **Monthly usage.** A Company Owner or Admin sees the tenant's own usage month by month: uploads,
  storage, records, AI tokens and estimated AI cost, and exports.

**Why this priority**: All three are needed to run a tenant past the pilot stage. None blocks a
customer from doing research.

**Independent Test**: Each of the three can be tested alone. Edit an approved record twice and
read its history. Transfer ownership and confirm that at every moment exactly one or more Owners
existed. Compare one month's usage page with that month's metered usage.

**Acceptance Scenarios**:

1. **Given** a record created, reviewed, approved and then edited, **When** an Analyst opens its history, **Then** every data change and every review transition appears in time order, with actor, timestamp and before/after values.
2. **Given** a Viewer or Field Supervisor, **When** they request a record's history, **Then** access is refused.
3. **Given** an Owner who confirms a transfer to an active member, **When** the transfer completes, **Then** the recipient is an Owner, the previous Owner is a Company Admin, the tenant never had zero Owners, and the transfer is in the audit log.
4. **Given** a Company Admin, **When** they look for the ownership-transfer action, **Then** it is not available to them.
5. **Given** a tenant's usage page for a month, **When** an Owner or Admin opens it, **Then** the figures equal that month's metered usage, and AI usage is broken down by purpose and by provider.

---

### User Story 9 — Per-purpose AI tuning and AI usage detail (Priority: P3)

The Platform Super Admin tunes AI routing purpose by purpose: extraction, summaries, chat,
insights and classification. They see, for each purpose and provider, the cost, latency, failure
and fallback rates, and evaluation score. They can trial a configuration change against the
evaluation set before applying it, and can revert any applied change.

**Why this priority**: R1 already routes, falls back and meters across all three providers. This
story adds evidence and control for an operator tuning cost and quality, which matters more as
tenant count grows than at the start of R2.

**Independent Test**: Change one purpose's model and fallback order through the screen. The
change takes effect without a deploy, is recorded in the platform audit log, and the per-purpose
figures attribute later calls to the new configuration. Reverting restores the previous
configuration exactly.

**Acceptance Scenarios**:

1. **Given** the Platform Super Admin, **When** they open AI usage detail for a month, **Then** they see tokens, estimated cost, latency, failure rate and fallback rate per tenant, purpose and provider.
2. **Given** a proposed change to a purpose's configuration, **When** the operator runs a trial, **Then** the evaluation set is run against the proposed configuration and its score and cost are shown beside the current configuration's, before anything is applied.
3. **Given** an applied change, **When** the operator reverts it, **Then** the prior configuration is restored and both actions are in the platform audit log.
4. **Given** a tenant Owner or Admin, **When** they open their tenant's AI settings, **Then** they can still do only what R1 allows (switch external processing off, express a preference among platform-enabled providers, set a monthly cap). No per-purpose routing, model or fallback control is exposed to them.

---

### User Story 10 — Scheduled reports (Priority: P3, conditional on A11)

Gate 4 requires that the scheduled-reports **decision is recorded**. This story is **built only if
the product owner decides under A11 to build scheduled reports in R2**. If they decide R3, or to
drop the feature, the story is out of scope and only acceptance scenario 1 applies.

When built: an Analyst schedules a saved report to be generated on a recurring schedule and emailed
to a list of recipients.

**Why this priority**: The requirement was explicitly deferred, not dropped (FB-014). Building it
depends on a decision that is not yet taken. R2 is planned and sized without this story, and it
joins P4 only if A11 decides "build in R2" (Clarifications, 2026-12-14).

**Independent Test**: Scenario 1 is tested by checking the decision registry. If the feature is
built: schedule a weekly report, advance the clock, and check that each recipient receives the
report in their language, and that a removed member stops receiving it.

**Acceptance Scenarios**:

1. **Given** Gate 4, **When** it is assessed, **Then** A11's decision (R2, R3 or drop) is recorded in the decision registry with its date, and the R1 placeholder for scheduled reports is either built on or left documented as deferred.
2. **Given** the feature is built, **When** an Analyst schedules a saved report weekly on Sunday, **Then** each run regenerates it from current approved data and emails it to each recipient in that recipient's language.
3. **Given** the feature is built, **When** a recipient is no longer a member of the tenant, **Then** they stop receiving it, and nothing is ever sent to an address outside the tenant's membership.

---

### Edge Cases

- **Mixed currencies.** Prices or revenues recorded in several currencies are converted to the base currency at the rate for their date. Where no rate exists, the figure is excluded and the view names how many were excluded and why. It is never converted at an arbitrary rate.
- **Archived competitor.** An archived competitor disappears from analytical views, the positioning map, the gap list and new insights. Existing saved insights and reports that cite it keep their citations and show it as archived.
- **Approved record later edited.** Analytical views follow the approved-edit policy already defined for R1 (`data-lifecycle.md` §6–§7), with the same "last computed, recomputing" marker spec `010` uses.
- **One-company tenant.** With no competitors, comparative views show an empty state that asks for a competitor. The SWOT can still run on our own data, and its opportunities and threats state that no competitor data exists.
- **Overlapping branches.** Branches at the same coordinates are clustered on the map and listed when the cluster is opened. A branch with no approved coordinates is listed as unmapped and never placed at a default location.
- **Insight request too large.** A tenant with more approved facts than one generation can use gets a draft built from aggregates only, with a note on what was summarised. The request is never cut off silently.
- **AI provider outage during insight generation.** The request falls back across providers as configured. If all fail, the Analyst sees the job as failed with a retry action, and no partial insight is saved.
- **Custom date ranges.** The analytical views accept a free start and end date, which the R1 comparison does not (spec `010` defers it here). An empty range, or one ending before it starts, is rejected with a message.
- **Ownership transfer race.** Two Owners transferring at once, or a recipient removed mid-transfer, must still leave at least one Owner at every instant. The later transfer fails with a clear message.
- **Project contents visibility.** If a user cannot see an attached item, the workspace neither lists it nor shows an item count that reveals it exists.
- **Report language versus data language.** An Arabic report of a competitor with only English names shows those names as recorded, inside a right-to-left layout.
- **Holiday calendar.** Founding Day (Mon 22 Feb 2027) falls in P4. Ramadan working hours and an Eid al-Fitr near the R2 date may reduce capacity (A22, R19). See Assumptions for how scope is protected.

## Requirements *(mandatory)*

### Functional Requirements

**Cross-cutting (apply to every story)**

- **FR-001**: Every R2 view, chart, map, insight and report MUST use approved data only. A draft, submitted, under-review, rejected or correction-requested record contributes to no figure.
- **FR-002**: Every R2 surface MUST be fully usable in English and Arabic: right-to-left layout, charts with mirrored axes and legends, locale-formatted numbers, currencies and dates, and no untranslated text.
- **FR-003**: Every R2 screen MUST render in both the dark (default) and light themes.
- **FR-004**: Every R2 surface MUST enforce the role matrix in `roles-and-permissions.md` server-side. Hiding a control is never the control.
- **FR-005**: A user of one tenant MUST NOT be able to see, infer, cite or export any data of another tenant through any R2 surface, including counts, map points, insights, report sections and usage figures.
- **FR-006**: Every figure on an analytical view MUST state which data it uses and link through to the records behind it, which the caller can open.
- **FR-007**: Every R2 export, report generation, ownership transfer, insight edit, project-membership change and AI configuration change MUST be recorded in the appropriate audit log: tenant events in the tenant's log, platform events in the platform log.
- **FR-008**: Records entered through any R2 screen MUST enter review. No R2 path may create an approved record.
- **FR-009**: Field Supervisors MUST NOT have access to the analytical views, the positioning map, the gap list, AI insights or the report builder in R2. In a research project workspace they MUST see only items within their assigned scope.

**Pilot feedback (US1)**

- **FR-010**: The project MUST keep a must-fix register for pilot feedback. Each item records its description, classification, who classified it and when, its status, and on closure the change and the test that proves the fix.
- **FR-011**: Gate 4 MUST NOT pass while any must-fix item is open, unless the product owner has recorded a decision reclassifying it.

**Analytical dashboards (US2)**

- **FR-012**: Users MUST be able to view price positioning per product and per product category: minimum, average and maximum price per company, and each company's price index against the market average, in the base currency.
- **FR-013**: Users MUST be able to view market share by segment and period, and trend lines over a chosen range for revenue, headcount, rating and price.
- **FR-014**: Users MUST be able to view our branches and competitor branches on one map, with filters, an optional density layer, and, for each of our branches, the distance to the nearest competitor branch.
- **FR-015**: All analytical views MUST share one filter set (competitors, period, region with its sub-regions, product category). Changing a filter applies to every view.
- **FR-016**: Analytical views MUST accept calendar month, quarter and year periods, and a custom start and end date.
- **FR-017**: Each analytical view MUST show an empty state that names the data it needs when nothing approved matches the filters.

**Positioning map and gaps (US3)**

- **FR-018**: Users MUST be able to choose any two different axes from a fixed list of approved metrics — at least price index, feature coverage, average rating, branch count, headcount and market share — and see each selected company plotted once.
- **FR-019**: A company missing an approved value on either chosen axis MUST be listed as not plotted, with the reason, and never placed at zero.
- **FR-020**: The system MUST produce a ranked gap-and-opportunity list across four gap types: feature, segment, price band and region. A gap is an item where at most one tracked competitor has approved presence.
- **FR-021**: Gaps MUST be ranked first by the number of tracked competitors absent, then by whether our company is also absent (an open opportunity ranks above one we already hold). Each gap MUST show the basis of its rank.

**AI insights (US4)**

- **FR-022**: Owners, Admins and Analysts MUST be able to generate a SWOT for our company, and a positioning summary with three to five recommended moves.
- **FR-023**: Insights MUST be generated only from aggregated approved facts visible to the requesting user, and every item MUST cite at least one record that the user can open.
- **FR-024**: Every insight MUST be labelled AI-generated wherever it appears, including in reports and exports, and MUST record the prompt version that produced it.
- **FR-025**: Users allowed to generate MUST be able to edit and save an insight. An edited insight MUST be marked human-edited, keep the AI-generated original, and record the editor and time.
- **FR-026**: An insight item whose cited record can no longer be opened MUST be flagged as having a stale source.
- **FR-027**: Insight generation MUST be refused with an explanatory message when the tenant has turned off external AI processing, has reached its monthly AI cap, or the insight purpose is disabled platform-wide. The request MUST NOT be silently served by another model class.
- **FR-028**: Viewers MUST be able to read saved insights. (Field Supervisor exclusion is FR-009.)

**Sales, revenue, campaigns and promotions (US5)**

- **FR-029**: Company pages (competitors and our company) MUST have a sales tab that presents reported revenue and estimated sales as separately labelled series, each figure with its source and period.
- **FR-030**: Company pages MUST have a campaigns tab listing campaigns, promotions and messaging by period. Each promotion MUST show its product, start and end dates and mechanics.
- **FR-031**: Users MUST be able to see, for a date range, the promotions of all tracked companies that overlap it, grouped by product or category.

**Research project workspace (US6)**

- **FR-032**: Each project MUST have a workspace that lists its attached competitors, uploads, visits, observations, analyses, insights, AI conversations and reports, limited to items the caller can already see.
- **FR-033**: Owners and Admins MUST be able to add and remove project members with a project role of lead, contributor or reader.
- **FR-034**: Project membership and project role MUST NOT grant, widen or remove any permission. A test MUST prove that adding a user to a project changes nothing they can read or write.
- **FR-035**: Users with project write permission MUST be able to archive and restore a project. Archiving hides it from the default list and keeps all data; deleting a project MUST NOT delete any attached item.

**Report builder (US7)**

- **FR-036**: Owners, Admins and Analysts MUST be able to create, edit and delete report definitions. A definition holds a title, ordered sections chosen from the available views, filters, an optional project and a language.
- **FR-037**: Regenerating a definition MUST use the approved data current at generation time, run in the background, notify the requester when done, and place the document in the exports list for 30 days.
- **FR-038**: Each generated report MUST contain a cover, the filters used, the selected sections in order, an appendix of the sources behind its figures, and an explicit "no data available" statement for any empty section.
- **FR-039**: Viewers MUST be able to regenerate and export saved reports but MUST NOT create or edit definitions.

**Deferred administration items (US8)**

- **FR-040**: Owners, Admins and Analysts MUST be able to view a market record's full history: every data change with actor, time and before/after values, interleaved with its review transitions. Viewers and Field Supervisors MUST NOT.
- **FR-041**: A Company Owner MUST be able to transfer ownership to another active member of the tenant through a confirmed action. The recipient becomes an Owner and the previous Owner becomes a Company Admin, and the tenant has at least one Owner at every instant.
- **FR-042**: Owners and Admins MUST be able to view their own tenant's usage month by month: uploads, storage, records, AI tokens, estimated AI cost broken down by purpose and provider, and exports. The figures MUST equal the metered usage for that month.

**AI tuning and usage detail (US9)**

- **FR-043**: The Platform Super Admin MUST be able to view, per month, tenant, purpose and provider: tokens, estimated cost, latency, failure rate and fallback rate.
- **FR-044**: The Platform Super Admin MUST be able to trial a proposed per-purpose configuration (provider, model, fallback order, limits) against the evaluation set, and compare its score and cost with the current configuration before applying it.
- **FR-045**: Applied configuration changes MUST take effect without a deploy, be recorded in the platform audit log, and be revertible to any earlier applied configuration.
- **FR-046**: Tenant-level AI control MUST remain exactly as in R1: an external-processing switch, a preference among platform-enabled providers, and a monthly cap. No tenant surface may expose per-purpose routing, models, fallback order or credentials.

**Scheduled reports (US10)**

- **FR-047**: Before Gate 4, the scheduled-reports decision (A11: R2, R3 or drop) MUST be recorded in the decision registry.
- **FR-048**: *(Applies only if A11 decides R2.)* Owners, Admins and Analysts MUST be able to schedule a saved report on a recurring schedule to recipients who are current members of the tenant. Each run MUST regenerate from current approved data and email each recipient in their own language. A recipient who leaves the tenant MUST stop receiving it.

### Key Entities

- **Must-fix item**: A pilot feedback entry with description, classification (must-fix, R2 candidate, R3, rejected), classifier, dates, status, and the closing change and test.
- **Analytical view**: A computed, approved-only aggregate (price positioning, share and trends, branch map, positioning map, gap list) for a filter set. It records when it was computed and links to its source records.
- **Gap**: One entry in the gap list — type (feature, segment, price band, region), the subject, competitors present and absent, our position, and its rank basis.
- **Insight**: An AI-drafted SWOT or positioning summary belonging to one tenant, optionally to a project. It holds cited items, an AI-generated original, an optional human-edited version, the editor, and the prompt version.
- **Sales estimate and reported revenue**: Two distinct market dimensions — store- or segment-level estimated sales versus company-reported revenue — each with source and period.
- **Campaign, promotion, messaging**: Marketing dimensions. A promotion links to a product and a date range.
- **Research project workspace**: The view of a project's attached items, together with project members and their project roles. It never acts as an access rule.
- **Report definition**: Title, ordered sections, filters, optional project and language. Regenerated into an export retained 30 days.
- **Record history entry**: One data change or review transition on a record, with actor, time and before/after values.
- **Monthly usage**: A tenant's per-month totals, with AI usage broken down by purpose and provider.
- **AI purpose configuration**: Per purpose: provider, model, fallback order and limits. A version history supports trial, apply and revert. Platform-owned.
- **Report schedule** *(conditional on A11)*: A saved report, a recurrence and a recipient list drawn from tenant members.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: At Gate 4, every must-fix item from the pilot is closed with a proving test, or reclassified by a recorded product-owner decision: zero open must-fix items.
- **SC-002**: For a tenant with 20 competitors and 50,000 approved records, each analytical view, the positioning map and the gap list shows its figures within 2 seconds for 95 % of loads.
- **SC-003**: On a seeded reference tenant, 100 % of figures on every analytical view, the positioning map and the gap list match a hand-computed expectation.
- **SC-004**: In 100 % of generated insights on the reference tenant, every item cites at least one record the requesting user can open, and zero citations resolve to a record outside the user's permissions or tenant.
- **SC-005**: An Analyst can generate, review, edit and save a SWOT in under 5 minutes, excluding generation wait time.
- **SC-006**: Adding any user to any project, with any project role, changes zero of their permissions, proven for all six roles.
- **SC-007**: A cross-tenant sweep over every R2 surface (views, map, insights, workspace, report sections, usage, history) returns no data from another tenant.
- **SC-008**: Every R2 screen passes the end-to-end acceptance scenarios in both English and Arabic and in both themes, with zero serious accessibility findings.
- **SC-009**: A saved report regenerated after an approval reflects the newly approved data 100 % of the time. An Arabic report is fully right-to-left, including its tables and charts.
- **SC-010**: A tenant's monthly usage page matches its metered usage exactly for every month shown.
- **SC-011**: A per-purpose AI configuration change takes effect without a deploy and can be reverted to its prior state in one action, and both actions appear in the platform audit log.
- **SC-012**: The scheduled-reports decision is recorded before Gate 4 (Thu 18 Mar 2027).

## Assumptions

- **This is the umbrella spec for R2.** Per `implementation-plan.md` §7 it is split into child specs at Gate 3. The user stories are the intended split lines. US1 and US10's decision part stay here as gate conditions.
- **R1 specs are prerequisites, not yet written.** Specs `002`, `003`, `006`–`009` and `011`–`014` are not on disk at the time of writing, and the tables behind several R2 screens (`promotions`, `campaigns`, `sales_estimates`, `analysis_insights`, `research_projects`, `reports`, `report_schedules`) do not exist yet. This spec assumes each ships in R1 with the schema and API that `traceability.md` assigns to R1. Anything that slips from R1 lands in P4 ahead of this spec's stories.
- **Gap definition and ranking (FR-020, FR-021)** were not defined by any earlier document. This spec's rule was confirmed by the product owner on 2026-12-14, with a fixed threshold that tenants cannot configure.
- **Positioning-map axes (FR-018)** are a fixed list of approved metrics, not free formulas.
- **Viewers read saved insights (FR-028),** as the product owner confirmed on 2026-12-14. The draft contract inventory (`api-contracts.md`) gives reading an insight a minimum role of Analyst. That entry is not yet frozen and must be updated when US4 is planned. This keeps it consistent with Viewers exporting reports that contain insight sections.
- **Field Supervisors stay out of the analytical surfaces (FR-009),** for the reason spec `010` gives: a tenant-wide aggregate cannot be narrowed to an assignment. A per-assignment dashboard would be a new requirement, not part of R2.
- **"Per-purpose AI provider tuning" is platform-only (FR-044–FR-046),** as the product owner confirmed on 2026-12-14. `ai.md` §3 says a tenant may do exactly three things, and R2 does not widen them. "Tuning" is read as evidence (per-purpose metrics, evaluation trial) and control (apply and revert) for the Platform Super Admin.
- **Insight regeneration keeps history.** Regenerating creates a new insight version and does not overwrite an edited one.
- **The previous Owner becomes a Company Admin after transfer (FR-041),** following spec `001` FR-029's promote-then-demote design.
- **Scheduled reports (US10) are conditional**, as the product owner confirmed on 2026-12-14. A11 is decided at Gate 2 (Thu 21 Jan 2027) as planned. Gate 4 requires only the recorded decision. US10's build scenarios apply only if the decision is R2, and R2 capacity is planned without them.
- **Capacity protection under A22.** Ramadan working hours and Eid al-Fitr may reduce P4's 30 working days. If capacity falls short, stories are protected in priority order (P1, then P2, then P3). An item moves to R3 only by a recorded product-owner decision; nothing is dropped silently (ADR 0008).
- **Performance targets** follow `implementation-plan.md` §6 (analysis p95 under 800 ms; dashboard under 2.5 s at 20 competitors and 50,000 records). SC-002 states them in user terms.
- **Out of scope for R2** (R3 per `roadmap.md` §2): billing and plans, automated collection (scraping, news, review sites), SSO, KML/GeoJSON import, mobile app, public API.

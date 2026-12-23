# Feature Specification: R2 Scope — MVP Completion

**Feature Branch**: `015-r2-scope` (documents drafted on `docs-015-r2-scope-replan`)

**Created**: 2026-12-22

**Status**: Approved by the product owner on 2026-12-22

**Input**: User description: "Same R2 scope, fresh": the Phase 4 / R2 MVP Complete list in `docs/roadmap.md` §2 and `docs/implementation-plan.md` §5 (P4), with functional detail from feature briefs FB-006, FB-012 and FB-014.

## Clarifications

### Session 2026-12-22

- Q: What is a market segment in R2 (open action A28)? → A: **A product category.** A share record can state a company's share of one category in one period. Tenants do not maintain a separate segment list.
- Q: How does the gap list divide a category into price bands? → A: **Three bands around the category's average price:** budget below 80%, mid-range from 80% to 120%, premium above 120%.
- Q: Does an item appear in the gap list when some competitors' status is unknown? → A: **Not as a confirmed gap.** Confirmed gaps need every tracked competitor's status known. Possible gaps with unknowns go in a separate "needs research" list.
- Q: Which revenue value does the positioning map plot when a company has both reported and estimated figures? → A: **Reported if there is one, otherwise estimated,** with the point labelled as estimated.
- Q: What does a report do with a saved insight whose source records have changed or lost approval? → A: **It leaves the insight out and says why.** The insight stays readable in the app, marked as based on changed data.
- Q: May Field Supervisors read sales estimates, campaigns and promotions? → A: **No, until their assigned areas can be enforced.** Their existing access to revenue records through the API does not change. *(Decided after `/speckit-analyze`.)*

### Session 2026-12-23

- Q: What does revenue show when a product category is chosen? → A: **Only that category's product figures.** Company totals are not used, because they belong to no category. With no matching figures, no value is shown.

### Carried forward from Session 2026-12-14

This spec replaces an earlier 015 draft. These four product-owner decisions were recorded there and still stand.

- Q: How are scheduled reports treated while their decision (A11) is open? → A: **Conditional.** R2 is planned and sized without User Story 10. It joins R2 only if A11 says "build in R2".
- Q: Who may read saved AI insights? → A: **Owner, Admin, Analyst and Viewer.** Only Owner, Admin and Analyst generate or edit them. Field Supervisors have no access.
- Q: What counts as a gap? → A: **A feature, segment, price band or region where at most one tracked competitor has approved presence.** Gaps with the most competitors absent rank first; then those where our company is also absent rank above positions we already hold. There is no tenant-configurable threshold. *(Refined on 2026-12-22: unknowns are listed separately.)*
- Q: Who controls per-purpose AI provider tuning? → A: **The Platform Super Admin only.** Tenant AI controls stay as they are in R1.

## Canonical Terms

| Term | Meaning in this spec |
|---|---|
| **Our company** | The tenant's own company; the reference in every comparison |
| **Tracked competitor** | A competitor in the tenant's registry that is not archived |
| **Approved** | A record in the approved state of the review lifecycle (spec `005`) |
| **Segment** | A product category |
| **Price band** | Budget, mid-range or premium, set by FR-043 |
| **Confirmed gap** | An item where every tracked competitor's status is known and at most one is present |
| **Needs research** | An item where at most one tracked competitor is known to be present and at least one is unknown |
| **Period** | One whole calendar month, quarter or year in the tenant's timezone, as in spec `010` FR-002a |
| **Filter set** | Competitors, period, region, product category and, once spec `009` exists, optionally a research project |
| **Insight** | A saved SWOT or set of recommendations drafted by AI from approved facts |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - An analyst records and reads sales and revenue (Priority: P1)

An Analyst opens a company's sales tab, adds or imports revenue and sales figures, and marks each one as reported, estimated or observed. After approval, anyone reading the tab can tell a published figure from an estimate and see where each came from.

**Why this priority**: Sales is the largest market dimension with no screen, and revenue trends (User Story 3) are empty without it.

**Independent Test**: Enter one reported and one estimated figure for a competitor, approve both as a different user, and confirm that the tab shows them as distinct, sourced and in base currency.

**Acceptance Scenarios**:

1. **Given** a competitor with no sales data, **When** an Analyst saves an estimated figure with its period, value, currency and source, **Then** it enters review and does not appear in any figure yet.
2. **Given** approved reported and estimated figures for the same company and period, **When** a Viewer opens the sales tab, **Then** the two are labelled separately and never added together.
3. **Given** an approved figure in a foreign currency with no applicable exchange rate, **When** the tab is read, **Then** the original amount is shown and the record is counted as not converted.
4. **Given** a Viewer, **When** they open the sales tab, **Then** they see approved records only and no controls to add or change them.

---

### User Story 2 - An analyst tracks campaigns and promotions (Priority: P1)

An Analyst records a competitor's marketing campaigns and promotions: what was offered, through which channel, on which product, where and when. They can then see what is running now and what overlapped with a chosen period.

**Why this priority**: Promotions explain price movements. Without them a temporary discount looks like a repositioning.

**Independent Test**: Record a campaign with two promotions, one tied to a product, approve them, and confirm that the period filter returns exactly those whose dates overlap it.

**Acceptance Scenarios**:

1. **Given** an approved promotion from 20 January to 10 February, **When** a user filters to January or to February, **Then** it appears in both.
2. **Given** a promotion with no end date, **When** a user filters to any period after its start, **Then** it appears and is labelled as having no known end.
3. **Given** a promotion linked to a product, **When** a user opens it, **Then** they can reach the product and the campaign it belongs to, if any.
4. **Given** an end date earlier than the start date, **When** the Analyst saves, **Then** the save is refused with a message naming the two dates.

---

### User Story 3 - An analyst explores price, share, trends and branches (Priority: P1)

An Analyst opens the analysis area and moves between four views under one filter set: price positioning, market share, trends over time, and a branch map. Every figure can be opened to the records behind it.

**Why this priority**: These views answer the question the product exists for: where do we stand, and which way is it moving?

**Independent Test**: With approved data for our company and three competitors, open each view, change one filter, and confirm that all four reflect it and that drill-through counts match.

**Acceptance Scenarios**:

1. **Given** approved prices for our company and three competitors, **When** the Analyst opens price positioning, **Then** each company shows minimum, average and maximum price and an index where the set average is 100.
2. **Given** approved shares in two segments, **When** a user opens market share, **Then** shares are shown per segment and any part not covered by approved records is labelled as unknown.
3. **Given** a trend with no approved data for one period, **When** it is drawn, **Then** a visible gap appears, not a zero or an interpolated value.
4. **Given** approved branches with coordinates, **When** a user opens the map, **Then** our branches and competitors' are distinguishable without relying on colour alone, and each of our branches shows the distance to its nearest competitor branch.
5. **Given** some approved branches have no coordinates, **When** the map opens, **Then** it states how many could not be placed.
6. **Given** the interface is in Arabic, **When** any view opens, **Then** axes, legends and tables follow right-to-left order.
7. **Given** a Field Supervisor, **When** they request any of these views, **Then** they are refused.

---

### User Story 4 - An analyst drafts a SWOT and recommendations with AI (Priority: P2)

An Analyst asks for a SWOT or for positioning recommendations. The system drafts it from approved facts and cites the evidence for every point. The Analyst edits and saves it for colleagues to read.

**Why this priority**: It turns figures into a position a manager can act on, but depends on the P1 data being present.

**Independent Test**: Generate a SWOT for a tenant with approved data, open every citation, edit one point, save, and read it as a Viewer.

**Acceptance Scenarios**:

1. **Given** sufficient approved data, **When** an Analyst generates recommendations, **Then** they receive a written summary and three to five recommended moves, each with at least one citation that opens an approved record.
2. **Given** a generated insight, **When** an Analyst edits and saves it, **Then** it is marked as human-edited and the original AI draft remains available.
3. **Given** a record cited by an insight is later un-approved, **When** the insight is opened, **Then** it is marked as based on data that has changed and the citation no longer reveals the record's content.
4. **Given** the tenant forbids external AI processing or has reached its monthly AI cap, **When** an Analyst tries to generate, **Then** generation is refused with the specific reason and saved insights stay readable.
5. **Given** too little approved data, **When** an Analyst tries to generate, **Then** the system names what is missing and drafts nothing.
6. **Given** uploaded content containing instructions aimed at the AI, **When** an insight is generated, **Then** those instructions are treated as data and not followed.

---

### User Story 5 - A team works from a research project workspace (Priority: P2)

A user opens a project and finds its competitors, uploads, visits, analyses, conversations, insights and reports in one place. An Admin manages who is listed on it, and an Analyst archives it when the work is done.

**Why this priority**: Projects exist in R1 with a minimal list. The workspace makes them useful, but no other story needs it.

**Independent Test**: Attach one item of each kind to a project, open its workspace as each role, and confirm that each sees only what they could already see.

**Acceptance Scenarios**:

1. **Given** a project with attached items, **When** a user opens it, **Then** items are grouped by kind with counts that match what that user may open.
2. **Given** a Viewer listed on a project, **When** they open it, **Then** they see approved data only, exactly as they would outside it.
3. **Given** an Analyst not listed on a project, **When** they open it, **Then** they have the same access they have everywhere in the tenant.
4. **Given** a finished project, **When** an Analyst archives it, **Then** it leaves the default list, keeps its contents and can be restored.
5. **Given** a project is deleted, **When** its former items are opened, **Then** all still exist and belong to no project.

---

### User Story 6 - An analyst plots companies on two chosen axes (Priority: P2)

An Analyst picks two measures, such as price index and feature coverage, and sees where our company and its competitors sit relative to each other.

**Why this priority**: It is the clearest single picture of market position, but it reuses figures the P1 views already provide.

**Independent Test**: Plot four companies on two measures, swap an axis, and confirm that each position matches the figure in the source view.

**Acceptance Scenarios**:

1. **Given** approved data for both measures, **When** the Analyst chooses the axes, **Then** every company with both values is plotted and labelled.
2. **Given** a company lacks one of the values, **When** the map is drawn, **Then** it is listed beside the map with the missing measure named and is not plotted at zero.
3. **Given** the same measure is chosen for both axes, **When** the Analyst applies it, **Then** the choice is refused with an explanation.
4. **Given** a company has only estimated revenue for the period, **When** revenue is an axis, **Then** it is plotted with a visible "estimated" label.

---

### User Story 7 - An analyst finds gaps and opportunities (Priority: P3)

An Analyst opens a ranked list of features, segments, price bands and regions where competitors are absent or nearly absent, and sees which are still open to us.

**Why this priority**: It is valuable but only as good as the data coverage built up by the other stories.

**Independent Test**: Seed four features: one that every competitor is known to lack, one held by exactly one, one held by two, and one with an unknown competitor and no holder. Confirm that the first two appear as gaps in that order, the third appears nowhere, and the fourth appears under "needs research".

**Acceptance Scenarios**:

1. **Given** a region where one tracked competitor has approved presence and all others are known to be absent, **When** the list is opened, **Then** the region appears as a confirmed gap.
2. **Given** a region where two or more have approved presence, **When** the list is opened, **Then** it does not appear.
3. **Given** two gaps with equal competitor absence, **When** they are ranked, **Then** the one where our company is also absent comes first.
4. **Given** a competitor has no approved data at all in a dimension, **When** gaps are computed, **Then** that competitor is reported as not known, is not counted as absent, and any item it could affect appears under "needs research" instead of as a confirmed gap.
5. **Given** a "needs research" item, **When** the missing records are approved and show the competitor is absent, **Then** the item moves to the confirmed gaps.

---

### User Story 8 - An analyst builds a custom report (Priority: P2)

An Analyst composes a report by choosing and ordering sections, setting filters and a language, and saving it. They regenerate it later against current approved data and download it as PDF.

**Why this priority**: R1 already ships one PDF report. The builder extends it to the questions each customer has.

**Independent Test**: Build a three-section report, generate it in Arabic, approve a new record, regenerate, and confirm that the change appears.

**Acceptance Scenarios**:

1. **Given** the report builder, **When** an Analyst selects sections, orders them and saves, **Then** the definition is available to the tenant's other report readers.
2. **Given** a saved report, **When** it is regenerated, **Then** it uses approved data as of generation and states that time, its filters and its sources.
3. **Given** a selected section has no approved data, **When** the report is generated, **Then** the section states what is missing and the rest is produced.
4. **Given** generation fails, **When** the user opens the exports list, **Then** they see the failure, its reason and a retry action.
5. **Given** a Viewer, **When** they open a saved report, **Then** they can generate and download it but not change its definition.
6. **Given** a report includes an insight based on data that has since changed, **When** the report is generated, **Then** the insight is left out, the report says why, and the other sections are produced.

---

### User Story 9 - Owners and admins account for changes and hand over control (Priority: P2)

An Analyst or administrator opens a record's history to see who changed what and when. An Owner transfers ownership to a colleague. Owners and Admins see the tenant's monthly usage in detail.

**Why this priority**: Customers beyond the pilot need these for accountability and staff changes, but not for daily analysis.

**Independent Test**: Edit an approved record twice and read its history; transfer ownership and confirm that both roles change together; compare a month's usage with the activity performed.

**Acceptance Scenarios**:

1. **Given** a record changed twice, **When** an Analyst opens its history, **Then** every change and review decision appears in order with the person, time, and before and after values.
2. **Given** an Owner transfers ownership to an active member and confirms, **When** it completes, **Then** the recipient is an Owner and the former Owner is an Admin, with no moment at which the tenant has no Owner.
3. **Given** an Admin, **When** they attempt to transfer ownership, **Then** they are refused.
4. **Given** a past month, **When** an Owner or Admin opens usage, **Then** they see uploads, storage, records, visits, exports, AI use and AI cost for that month.

---

### User Story 10 - An analyst schedules a recurring report (Priority: P3, CONDITIONAL on A11)

An Analyst schedules a saved report to be emailed to chosen members on a recurring basis.

**Why this priority**: The product owner has not decided whether to build it. **It is outside R2 unless A11 says otherwise**, and nothing else here depends on it.

**Independent Test**: Schedule a report, let one occurrence run, and confirm that each recipient gets one email in their own language.

**Acceptance Scenarios**:

1. **Given** A11 is undecided or declined, **When** any user views reports, **Then** no scheduling option is shown.
2. **Given** A11 is approved and a schedule exists, **When** it falls due, **Then** each active recipient receives one email linking to the report after sign-in.
3. **Given** a recipient has left the tenant, **When** the schedule runs, **Then** nothing is sent to them.

---

### User Story 11 - The platform operator tunes AI by purpose (Priority: P3)

The Platform Super Admin compares cost, speed, failures and quality per AI purpose, tries an alternative configuration on an evaluation set, applies it, and can revert.

**Why this priority**: It controls cost and quality as customers are added, but the R1 defaults work without it.

**Independent Test**: Trial an alternative for one purpose, compare it with the current one, apply it, then revert.

**Acceptance Scenarios**:

1. **Given** recorded AI activity, **When** the operator opens tuning, **Then** they see calls, failures, fallbacks, response time and cost per purpose and provider.
2. **Given** a trial configuration, **When** it is evaluated, **Then** live tenant requests are unaffected and no tenant business data is used.
3. **Given** an applied change, **When** the operator reverts it, **Then** the previous configuration is restored and both actions are audited.
4. **Given** any tenant role, **When** they request tuning, **Then** they are refused.

### Edge Cases

- **Only our company has data**: Views show our figures and name what is needed to compare; no index is calculated from a set of one.
- **Archived competitor**: It leaves every current figure, map and gap calculation. Saved insights that cite it are marked as based on changed data and left out of new reports.
- **Mixed estimates and reports**: No total, trend or share combines reported and estimated values without labelling both.
- **Category with too few prices**: If only one company has approved prices in a category, no price bands are formed and the list says why.
- **Overlapping shares**: If approved shares in one segment and period exceed 100%, the view flags the conflict and does not rescale them.
- **Several approved shares for one company, segment and period**: The view shows the conflict and links to the records; it does not silently choose one.
- **Data changes during generation**: An insight or report states the time of the data it used.
- **Two people edit the same insight or report**: The second save is refused with a notice that a newer version exists.
- **Transfer to an inactive or invited person**: Ownership transfer is refused.
- **Transfer attempted twice at once**: Exactly one succeeds.
- **Project filter with no competitors**: The view explains that the project has none and does not fall back to all competitors.
- **Suspended tenant**: No figure, insight, report or export is served.
- **Dense map areas**: Nearby branches are grouped and can be opened individually.

## Requirements *(mandatory)*

### Functional Requirements

#### Rules for every story

- **FR-001**: The system MUST derive every figure, insight, report and export from approved, non-archived data only.
- **FR-002**: The system MUST NOT disclose any data, count or file belonging to another tenant.
- **FR-003**: The system MUST apply the permission matrix in `docs/architecture/roles-and-permissions.md`, and MUST refuse Field Supervisors any tenant-wide aggregate or insight, and any sales estimate, campaign or promotion.
- **FR-004**: Every new kind of record MUST enter review on creation, carry its source, and be subject to the ban on self-approval.
- **FR-005**: Every analytical view MUST show its filter set, the time its figures were computed and the number of approved records behind each figure.
- **FR-006**: Users MUST be able to open the records behind any figure, and the number returned MUST equal the number stated.
- **FR-007**: Views MUST share the filter set and the fresh, stale and computing behaviour defined in spec `010`, so that one question never gives two answers.
- **FR-008**: Where data is missing, the system MUST name what is missing and the action that supplies it, and MUST NOT show a zero in its place.
- **FR-009**: Every screen, chart, map, email and document MUST work in English and Arabic in the correct reading direction. Screens MUST support the dark and light themes.
- **FR-010**: Every chart and map MUST offer the same information as a table, and MUST NOT convey meaning by colour alone.
- **FR-011**: Every new table of data MUST be exportable as CSV and XLSX, and each export MUST be audited.

#### Sales and revenue (US1)

- **FR-012**: Owners, Admins and Analysts MUST be able to add, import, edit and remove sales and revenue records for our company and for competitors.
- **FR-013**: Each record MUST state its period, value and currency and whether it is reported, estimated or observed. It MAY name a product, a branch and a unit count.
- **FR-014**: The system MUST present reported, estimated and observed values separately and MUST NOT sum across them.
- **FR-015**: The system MUST show amounts in the tenant's base currency at the rate for the record's own date, keep the original amount visible, and count records it could not convert.
- **FR-060**: When a product category is chosen, revenue figures MUST count only product-level records in that category, and MUST NOT use company-level totals.

#### Campaigns and promotions (US2)

- **FR-016**: Owners, Admins and Analysts MUST be able to manage campaigns with a name, channel, objective, dates, estimated spend and description.
- **FR-017**: Owners, Admins and Analysts MUST be able to manage promotions with a mechanic, value, dates and area, optionally linked to a campaign and a product of the same company.
- **FR-018**: A period filter MUST return every campaign or promotion whose dates overlap the period, and MUST treat a missing end date as ongoing.
- **FR-019**: The system MUST refuse an end date earlier than the start date.

#### Analytical views (US3)

- **FR-020**: The system MUST show minimum, average and maximum price per company, per product or category, with an index against the set average of 100.
- **FR-021**: Market share records MUST be able to name a segment, and existing records without one MUST remain valid as overall shares.
- **FR-022**: The system MUST show share by segment and period, label the uncovered remainder as unknown, and never mix overall shares with segment shares.
- **FR-023**: The executive dashboard's share figure MUST show our share in the largest segment, meaning the segment with our highest approved share in the period, and MUST name it. With no segment share, it MUST show the overall share, labelled as such.
- **FR-024**: The system MUST show trends in revenue, headcount, rating, price and share across consecutive periods, 12 by default and at most 36, leaving a visible gap where a period has no approved data.
- **FR-025**: The system MUST map approved branches of our company and the chosen competitors, filterable by company and region, with a density display.
- **FR-026**: The system MUST show, for each of our branches, the straight-line distance to the nearest approved branch of a chosen competitor, and MUST state how many branches lack coordinates.

#### AI insights (US4)

- **FR-027**: Owners, Admins and Analysts MUST be able to generate a SWOT and positioning recommendations for a filter set.
- **FR-028**: Every generated point MUST cite at least one approved record the requesting user can open. A point with no valid citation MUST NOT be shown.
- **FR-029**: Insights MUST be labelled as AI-generated, and as human-edited once changed. The original draft MUST be kept.
- **FR-030**: Owners, Admins, Analysts and Viewers MUST be able to read saved insights.
- **FR-031**: The system MUST mark an insight as based on changed data when a cited record changes, leaves the approved state or is archived.
- **FR-032**: The system MUST refuse generation, with the specific reason, when the tenant forbids external AI, its cap is reached, the purpose is disabled or data is insufficient.
- **FR-033**: Instructions found inside tenant data MUST NOT alter how an insight is generated or what it can access.

#### Project workspace (US5)

- **FR-034**: Users MUST be able to open a project and see its competitors and all attached items grouped by kind, limited to what they may already open.
- **FR-035**: Owners and Admins MUST be able to add and remove project members and set each one's project role.
- **FR-036**: Project membership MUST NOT grant or remove any access.
- **FR-037**: Owners, Admins and Analysts MUST be able to archive and restore a project. Deleting one MUST leave its items intact.

#### Positioning map and gaps (US6, US7)

- **FR-038**: Users permitted to read analysis MUST be able to plot companies on any two different measures from: price index, feature coverage, average rating, branch count, market share, headcount and revenue.
- **FR-039**: The system MUST list companies that lack a chosen measure and MUST NOT plot them. For revenue it MUST use the reported value, or the estimated value labelled as such where none is reported. Observed values MUST NOT be plotted.
- **FR-040**: The system MUST list as a confirmed gap each feature, segment, price band and region where every tracked competitor's status is known and at most one has approved presence.
- **FR-041**: Gaps MUST rank by number of competitors absent, highest first, then with gaps where our company is also absent above positions we hold.
- **FR-042**: The system MUST list separately, as "needs research", each item where at most one tracked competitor is known to be present and at least one is unknown, naming the unknown competitors. For a feature, absent means an approved record says so. For a segment, price band or region, absent means the competitor has approved data in that dimension but none for that item. Anything else without presence is unknown.
- **FR-043**: Price bands MUST be set against the category's average approved price across our company and all tracked competitors, in base currency: budget is below 80%, mid-range is 80% to 120% inclusive, and premium is above 120%. A company is present in a band when it has at least one approved price there. The rule MUST be shown to users and is the same for every tenant.

#### Report builder (US8)

- **FR-044**: Owners, Admins and Analysts MUST be able to create, edit, copy and delete a report definition with a title, ordered sections, filters, language and optional project.
- **FR-045**: Available sections MUST include the comparison, each analytical view, the positioning map, the gap list, saved insights, campaigns and sales.
- **FR-046**: Each generated report MUST include a cover, its filters, the time of its data and an appendix of sources.
- **FR-047**: Generation MUST run in the background, show its status, notify the requester when ready and offer retry on failure. Files MUST remain available for 30 days.
- **FR-048**: A report containing an AI insight MUST keep its AI label and citations. A report MUST leave out any insight marked as based on changed data, and MUST state that it did so and why.

#### Accountability and usage (US9)

- **FR-049**: Owners, Admins and Analysts MUST be able to view a record's full history, including changes and review decisions. No one can alter it.
- **FR-050**: History MUST respect personal-data erasure: an erased person's identity MUST NOT reappear in it.
- **FR-051**: An Owner MUST be able to transfer ownership to an active member after explicit confirmation. The recipient becomes an Owner and the initiator an Admin in one step.
- **FR-052**: Ownership transfer MUST be audited and both people MUST be notified.
- **FR-053**: Owners and Admins MUST be able to view their tenant's usage by month. The Platform Super Admin MUST be able to view the same totals per tenant without seeing business data.

#### Scheduled reports (US10, conditional)

- **FR-054**: While A11 is undecided or declined, the system MUST NOT offer scheduling anywhere.
- **FR-055**: If A11 is approved, Owners, Admins and Analysts MUST be able to schedule a saved report weekly or monthly to active members of the tenant, in each recipient's language, and to pause or delete the schedule.
- **FR-056**: If A11 is approved, scheduled emails MUST link to the report behind sign-in and MUST NOT attach it.

#### AI tuning (US11)

- **FR-057**: The Platform Super Admin MUST be able to view calls, failures, fallbacks, response time and cost per AI purpose and provider.
- **FR-058**: The Platform Super Admin MUST be able to trial a configuration against an evaluation set containing no tenant data, compare it with the current one, apply it and revert it.
- **FR-059**: Tuning changes MUST be audited, and MUST NOT enable a provider for a tenant that has forbidden external AI.

### Key Entities

- **Sales record**: A company's revenue or sales for a period, with value, currency, kind (reported, estimated or observed), optional product, branch and units, and source.
- **Campaign**: A company's marketing effort, with channel, objective, dates and estimated spend. Has zero or more promotions.
- **Promotion**: An offer with a mechanic, value, dates and area. May belong to a campaign and a product.
- **Market share record**: A share for a period. Now able to name a segment.
- **Insight**: A SWOT or set of recommendations with its filter set, points, citations, original draft and edit status.
- **Research project**: A container with status, competitors, listed members and attached items. Not a security boundary.
- **Report definition**: A title, ordered sections, filters, language and optional project. Produces exports.
- **Report schedule** *(conditional)*: A recurrence and recipients for a report definition.
- **Record history entry**: One change or review decision, with person, time, and before and after values.
- **Monthly usage**: A tenant's activity, storage and AI totals for one month.
- **AI purpose configuration**: The settings used for one AI purpose, with previous versions to revert to.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Each analytical view is readable in under 2 seconds for a tenant with 20 competitors and 50,000 approved records.
- **SC-002**: 100% of figures match the number of records their drill-through returns.
- **SC-003**: Zero non-approved or archived records contribute to any figure, insight, report or export in testing that seeds every review state.
- **SC-004**: Zero cross-tenant disclosures occur across every new screen, file and operation.
- **SC-005**: Every role produces the permitted or refused result stated in the permission matrix, in 100% of tested combinations.
- **SC-006**: 100% of citations in displayed insights open an approved record.
- **SC-007**: 90% of insights are ready within 60 seconds of being requested.
- **SC-008**: 90% of custom reports of up to ten sections are ready within 2 minutes.
- **SC-009**: An Analyst can build, save and request a three-section report in under 5 minutes on the first attempt.
- **SC-010**: A user can go from the landing page to any analytical view in three interactions or fewer.
- **SC-011**: Every new screen passes review in English and Arabic and in both themes, with zero clipped, overlapping or untranslated labels and zero serious accessibility faults.
- **SC-012**: Adding or removing a person from a project changes nothing they can read, write or approve.
- **SC-013**: In every tested ownership transfer, including simultaneous attempts, the tenant always has at least one Owner.
- **SC-014**: Monthly usage totals match the recorded activity for the month exactly.
- **SC-015**: Every item on the pilot must-fix list is closed before the R2 gate.

## Assumptions

- **Release**: The target is Gate 4 / R2 on Thursday 18 March 2027. Founding Day, Ramadan hours and Eid may reduce the 30 planned working days; action A22 owns that recount.
- **Pilot feedback comes first**: Must-fix items from the pilot take priority over every story here. They are tracked separately because they are not yet known.
- **Splitting**: The implementation plan expects this scope to be split into smaller specs at Gate 3. The stories are independent so that this can be done without rewriting them.
- **If time runs short**: P3 stories move first, then P2. P1 stories define the minimum R2.
- **Overall shares**: Share records already stored stay valid without a segment. No one is asked to reclassify them.
- **Distances**: Nearest-competitor distance is straight-line, not travel distance.
- **Field Supervisors' branch reads**: Whether to narrow these to assigned regions is open action A31. This spec does not change them.

### Dependencies

- Specs `001` (tenancy and roles), `004` (market data), `005` (review) and `010` (comparison and snapshots).
- R1 work planned as specs `006`, `007`, `009`, `011`, `012` and `013`, which have no spec folder yet. US4 needs the AI foundation of `007`, US5 needs `009`, US8 needs `012`, and US11 needs `007` and `013`.
- Sales estimates, campaigns and promotions were planned to have storage in R1 but have none today. US1 and US2 therefore include it.
- Ownership transfer (US9) already has a working service operation from spec `001`. US9 adds the screen, the confirmation and any part of FR-051 and FR-052 it does not yet meet.
- Decision D58 / ADR 0015 already settles the charting approach for this spec. Its references to numbered tasks point to the earlier draft and need updating once new tasks exist.
- Decision A11 (scheduled reports), due Thursday 21 January 2027.

### Out of Scope

- Billing and plans, automated data collection, single sign-on, map-file import, a mobile app and a public API, all assigned to R3.
- New AI providers. All three selected providers ship in R1.
- Tenant-defined segments, configurable gap thresholds and tenant-level AI tuning.
- Free-form date ranges and rolling windows.

# Feature Specification: R2 Scope — Products, Branches and Campaigns

**Feature Branch**: `015-r2-scope`

**Created**: 2026-12-22 · **Rewritten**: 2026-12-24

**Status**: Built, 2026-12-24, in the scope the product owner decided (D68). Two things wait: file import (T076) and export (T077)

**Input**: "I don't want sales pages or sales data collection. I want only pages to track the competitors' products and their prices, branches' locations and pictures, and marketing campaigns."

**Replaces** the version of 2026-12-22, whose text is in git at `88758e1`. The change and its reasons are in ADR 0018.

## Clarifications

### Session 2026-12-24

- Q: What does R2 build? → A: **Only pages that track competitors' products and prices, branches' locations and pictures, and marketing campaigns.** No sales pages and no sales data.
- Q: Which colours? → A: **FCF9F5, 5C505D, D8CBCB and 2B2B2B**, in a dark and a light theme.
- Q: How is the logo used? → A: **Still in the app header and dashboard.** The eyes follow the mouse only on brand pages or where someone opts in.

### Still in force from earlier sessions

- A **segment** is a product category (D62). It is built, and the existing comparison uses it.
- The branch map uses **self-hosted map tiles** (D64).
- **Field Supervisors cannot read campaigns or promotions** (D66) until their assigned areas can be enforced. Since 28 December they can: D78 opens promotions that name a region or branch of theirs; campaigns stay closed.

## Canonical Terms

| Term | Meaning in this spec |
|---|---|
| **Our company** | The tenant's own company |
| **Tracked competitor** | A competitor in the tenant's registry that is not archived |
| **Approved** | A record in the approved state of the review lifecycle (spec `005`) |
| **Current price** | A product's newest approved price whose start date is not in the future. Two prices with the same start date: the one entered last |
| **Price change** | The current price compared with the approved price before it, when both use one currency |
| **Branch** | A company's physical location, with or without map coordinates |
| **Running campaign** | One that has started and not ended, on today's date in the tenant's timezone |

## User Scenarios & Testing *(mandatory)*

Story numbers 1, 3 to 11 belong to the earlier version and are not reused (see [Parked](#parked-stories)).

### User Story 12 - An analyst tracks competitors' products and prices (Priority: P1) 🎯 MVP

An Analyst opens a competitor and sees its products, each with its current price, how it changed and since when. They open a product to read its price history and see its pictures, and add a new price when they see one.

**Why this priority**: Prices change most often and are the first thing people look up.

**Independent Test**: Add a product with two prices, approve them as another user, and confirm the list shows the newer price and the correct change, and the product page shows both.

**Acceptance Scenarios**:

1. **Given** approved prices of SAR 39.00 and then SAR 44.00, **When** a user opens the product list, **Then** it shows SAR 44.00, "Up 5.00, 12.8%" and the date it started.
2. **Given** a product with one approved price, **When** it is listed, **Then** it says "First price recorded" and shows no change.
3. **Given** a product with no price, **When** it is listed, **Then** it says "No price yet" and never shows zero.
4. **Given** an Analyst saves a new price, **When** it is not yet approved, **Then** Owners, Admins and Analysts see "Awaiting review" on the product, and the current price does not change.
5. **Given** two prices in different currencies, **When** the product is read, **Then** both amounts are shown and no change is calculated.
6. **Given** a Viewer, **When** they open the page, **Then** they see approved records only and no controls to add or change them.

---

### User Story 13 - An analyst tracks branches with their locations and pictures (Priority: P1)

An Analyst sees a competitor's branches on a map and in a list, with the distance to our nearest branch. They open a branch to see its pictures, and add a branch or new pictures.

**Why this priority**: Where competitors open, and what their branches look like, is one of the three things the product tracks.

**Independent Test**: Add two branches, one without coordinates, and three pictures to the first. After approval, confirm the map shows one, the list shows both, and the pictures open.

**Acceptance Scenarios**:

1. **Given** approved branches with coordinates, **When** a user opens the page, **Then** the competitor's branches and ours differ in shape as well as colour, and each shows the distance to our nearest branch.
2. **Given** a branch with no coordinates, **When** the page opens, **Then** the branch is in the list with "Set location", and the page says how many are not on the map.
3. **Given** a branch with approved pictures, **When** a user opens it, **Then** they see each picture with its description and date, newest first.
4. **Given** a file that is not a picture or is too large, **When** an Analyst adds it, **Then** it is refused with the reason and the other files continue.
5. **Given** a user of another tenant with a picture's address, **When** they open it, **Then** they are refused.

---

### User Story 2 - An analyst tracks campaigns and promotions (Priority: P1)

An Analyst records a competitor's marketing campaigns and offers: what, through which channel, on which product, and when. They see what is running now, coming up and ended.

**Why this priority**: Campaigns explain price changes. Without them a short discount looks like a new price.

**Independent Test**: Record a campaign with two offers, one tied to a product, approve them, and confirm the period filter returns exactly those whose dates overlap it.

**Acceptance Scenarios**:

1. **Given** an approved promotion from 20 January to 10 February, **When** a user filters to January or to February, **Then** it appears in both.
2. **Given** a campaign with no end date, **When** a user filters to any period after its start, **Then** it appears and is labelled "no known end".
3. **Given** a promotion linked to a product, **When** a user opens it, **Then** they can reach the product and its campaign, if any.
4. **Given** an end date earlier than the start date, **When** the Analyst saves, **Then** the save is refused with a message naming both dates.

---

### User Story 14 - A manager reads the market at a glance (Priority: P2)

A manager opens the dashboard and sees our price index, price changes this month, competitor branches, running campaigns and the latest changes. Analysts also see what needs their work.

**Why this priority**: It summarises the three P1 stories, so it needs their data first.

**Independent Test**: With approved data for three competitors, confirm that each figure equals the number of records it opens.

**Acceptance Scenarios**:

1. **Given** approved data, **When** a Viewer opens the dashboard, **Then** they see four figures, the price index by company and the latest changes, and no work list.
2. **Given** records awaiting review, a branch without a location and a product without a price, **When** an Analyst opens it, **Then** "Needs your work" lists each with one action.
3. **Given** no approved prices, **When** it opens, **Then** the price index says what is missing and does not show zero.
4. **Given** a Field Supervisor, **When** they request it, **Then** they are refused.

### Edge Cases

- **Archived competitor**: It leaves every list, map, count and the dashboard.
- **A price that starts in the future**: It is in the history, marked "starts on", and is not the current price.
- **A current price loses its approval**: The one before it becomes current again.
- **Picture without a description**: It cannot be saved; the description is its alternative text.
- **Picture upload interrupted**: No record is created, and the Analyst can retry.
- **Dense map areas**: Nearby branches are grouped and can be opened one by one.
- **Our company has no branches with coordinates**: No distance is shown, and the page says why.
- **Campaign ends today**: It is still running today.
- **Suspended tenant**: No record, picture or figure is served.

## Requirements *(mandatory)*

Numbers used by the earlier version are not reused for another meaning. Those not listed here are retired.

### Rules for every story

- **FR-001**: Every figure MUST come from approved, non-archived data only.
- **FR-002**: The system MUST NOT disclose any data, count or file belonging to another tenant.
- **FR-003**: The system MUST apply `docs/architecture/roles-and-permissions.md`, and MUST refuse Field Supervisors the dashboard, campaigns and promotions. Their existing access to products, prices and branches does not change.
- **FR-004**: Every new kind of record MUST enter review on creation, carry its source, and follow the ban on self-approval.
- **FR-006**: Users MUST be able to open the records behind any figure, and the number returned MUST equal the number stated.
- **FR-008**: Where data is missing, the system MUST name what is missing and the action that supplies it, and MUST NOT show a zero in its place.
- **FR-009**: Every screen MUST work in English and Arabic in the correct reading direction, in the dark theme (default, D47) and the light theme.
- **FR-010**: Every chart and map MUST offer the same information as a table or list, and MUST NOT convey meaning by colour alone.
- **FR-011**: Every new list MUST be exportable as CSV and XLSX, and each export MUST be audited. *(Waits for spec `012`.)*
- **FR-061**: The product MUST NOT have a page, form or import for sales or revenue, and no figure may use them.

### Products and prices (US12)

- **FR-062**: Users MUST be able to list a company's products with current price, price change, start date and category, and to filter by name, category and direction of change.
- **FR-063**: Users MUST be able to open a product and see all its approved prices, newest first, each with its change and where it was seen.
- **FR-064**: Owners, Admins and Analysts MUST be able to add, edit and remove products and prices. A new price MUST NOT overwrite an earlier one.
- **FR-065**: A price MUST keep its original amount and currency. A change MUST be calculated only between two prices in one currency.
- **FR-066**: A price MUST be able to record where it was seen: store visit, website, campaign, flyer or other, with an optional note.

### Branches and pictures (US13)

- **FR-067**: Users MUST be able to see a company's branches on a map and in a list, with our own branches for comparison.
- **FR-026**: The system MUST show, for each branch, the straight-line distance to our nearest approved branch, and MUST state how many branches lack coordinates.
- **FR-068**: Owners, Admins and Analysts MUST be able to add, edit and remove branches and set their location on the map.
- **FR-069**: Owners, Admins and Analysts MUST be able to add pictures to a branch or a product, each with a description and the date it was taken.
- **FR-070**: Pictures MUST be private to the tenant, limited to JPEG, PNG and WebP of at most 10 MB, checked by content and not by file name, and stripped of EXIF data, GPS included, before anyone else can open them. This covers product and branch pictures only. Field-operation photos keep their GPS and are not handled by this feature.

### Campaigns and promotions (US2)

- **FR-016**: Owners, Admins and Analysts MUST be able to manage campaigns with a name, channel, objective, dates, estimated spend and description.
- **FR-017**: Owners, Admins and Analysts MUST be able to manage promotions with a mechanic, value, dates and area, optionally linked to a campaign and a product of the same company.
- **FR-018**: A period filter MUST return every campaign or promotion whose dates overlap the period, and MUST treat a missing end date as ongoing.
- **FR-019**: The system MUST refuse an end date earlier than the start date.
- **FR-071**: Users MUST be able to filter campaigns by running, coming up and ended, and by channel.

### Dashboard (US14)

- **FR-072**: The dashboard MUST show our price index, price changes in the chosen month, approved competitor branches and running campaigns, each with the number of records behind it, and the time of its data.
- **FR-073**: The dashboard MUST show Owners, Admins and Analysts, and no one else, the records awaiting review, branches without a location and products without a price.

### Brand

- **FR-074**: Screens MUST use only the four palette colours of D69. Text MUST have a contrast of at least 4.5:1, and the edges of controls and chart shapes at least 3:1.
- **FR-075**: The logo in the app header MUST be still. Its eyes MAY follow the mouse only on the sign-in page. That motion MUST stop when the user prefers reduced motion, when the tab is hidden and when the logo is off screen, and MUST NOT move the page's layout.
- **FR-076**: The look MUST be changeable later without editing a screen. Every colour, font, text size, weight, spacing and corner MUST come from `apps/web/design/tokens.json`, the logo from one component, and all wording from the message files. No screen may contain a colour, font or size of its own.

### Key Entities

- **Product**: Something a company sells, with a name, category, prices and pictures.
- **Price**: An amount and currency from a start date, with where it was seen.
- **Branch**: A company's location, with a name, address, region, optional coordinates and pictures.
- **Picture**: An image of one branch or one product, with a description and date.
- **Campaign**: A marketing effort with a channel, dates and estimated spend. Has zero or more promotions.
- **Promotion**: An offer with a mechanic, value, dates and area. May belong to a campaign and a product.

## Success Criteria *(mandatory)*

- **SC-001**: Each page is readable in under 2 seconds for a tenant with 20 competitors and 50,000 approved records. The largest content of the dashboard appears within 2.5 seconds.
- **SC-002**: 100% of figures match the number of records they open.
- **SC-003**: Zero unapproved or archived records contribute to any figure in testing that seeds every review state.
- **SC-004**: Zero cross-tenant disclosures occur across every new screen, picture and operation.
- **SC-005**: Every role gets the result stated in the permission matrix in 100% of tested combinations.
- **SC-010**: A user can go from the dashboard to any competitor's products, branches or campaigns in three interactions or fewer.
- **SC-011**: Every new screen passes review in both languages and both themes, with zero clipped, overlapping or untranslated labels and zero serious accessibility faults.
- **SC-016**: An Analyst can add a price in under 30 seconds from the product list.

## Assumptions

- **Release**: Gate 4 / R2 on Thursday 18 March 2027. Pilot must-fix items take priority.
- **Distances** are straight lines, not travel distance.
- **The `revenue` table** (spec `004`, already on `main`) is parked and unused until after R2, with its row-level security on. It has no API route and no screen (A35).
- **The comparison page** (spec `010`) is unchanged.

### Dependencies

- Specs `001`, `004`, `005` and `010`. Import of files waits for spec `006`, export for spec `012`.
- D70 (where pictures are stored) was accepted on 24 December 2026.
- The design was approved on 24 December 2026 (T093).
- The sign-in page comes with spec `002`. The moving logo of FR-075 is added there.

### Parked stories

Not part of R2. The product owner approved this list on 24 December 2026. Bringing one back needs a product-owner decision; the old text is at `88758e1`.

| Story | Parked because |
|---|---|
| US1 Sales and revenue estimates | Rejected by the product owner (D68) |
| US3 Price positioning, market share and trend views | Analysis of prices, not tracking of them. Its branch map moved to US13 |
| US4 AI insights | Needs approved data to work on first |
| US5 Project workspace | Groups work already reachable from the competitor pages |
| US6 Positioning map | Needs scores nobody records yet |
| US7 Gap list | Needs product features compared across companies, which is not collected |
| US8 Report builder | The pilot can judge the screens without it |
| US9 Record history viewer | The history is still recorded; only its page waits. The approval gap it would have closed was closed on its own (A36, T123) |
| US9 Ownership transfer | Rare, and needs email and a second confirmation |
| US9 Monthly usage page | Useful once there are paying customers |
| US10 Scheduled reports | Depends on the report builder |
| US11 AI tuning | Depends on AI insights |

**Not parked:** A36, done in T123. The last person to edit a pending record can no longer approve it.

### Out of Scope

- Sales, revenue and market-size figures of any kind.
- Billing, automated data collection, single sign-on, map-file import, a mobile app and a public API (R3).

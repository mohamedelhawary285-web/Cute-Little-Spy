# T082 design brief — company header, sales page and sales form

**Status**: brief ready; the Claude Design it feeds is **not yet approved by the
product owner**. T030–T032 stay blocked until that approval exists
(`specs/015-r2-scope/tasks.md`, Phase 3 design gate).

**Sources**: `contracts/ui-contract.md` §3 (Sales row), `spec.md` US1 and
FR-012–FR-015, `data-model.md` §4–§5 and §9–§10, `research.md` R3–R5, `contracts/http-api.md` §1–§3,
`architecture/frontend.md`, `architecture/roles-and-permissions.md`.

**What this brief is not**: it does not choose the visual design. It states what
each screen must contain, every state it must define, and the constraints the
design must satisfy. Claude Design produces the screens; the product owner
approves them; only then are T030–T032 implemented from them.

## 1. Screens in scope

| # | Screen | Entry point |
|---|---|---|
| 1 | Company header with switcher and tabs | `/[locale]/app/competitors/[id]/layout.tsx` |
| 2 | Sales page | `/[locale]/app/competitors/[id]/sales/page.tsx` |
| 3 | Add / edit form for revenue and sales estimates | `/[locale]/app/competitors/[id]/sales/` (dialog or route — Claude Design decides) |

`[id]` accepts our own company as well as a competitor. The header is shared by
every tab of a company, so it must work for a company with no data at all.

## 2. Who sees what (the design must show all three)

| Caller | Sees | Controls |
|---|---|---|
| Owner, Admin, Analyst | all records of the company (draft, submitted, approved, rejected) | add, edit, delete, submit for review |
| Viewer | **approved rows only** | none |
| Field Supervisor | **refused** (V19): the standard refusal page, not an empty list | none |

A Viewer must have no add/edit/delete control rendered at all (not merely
disabled). A refused route shows the product's standard refusal, with the
reason that their role cannot view this.

## 3. Screen 1 — company header

Content, always:

- Company name, kind (ours / competitor), and the tenant's base currency.
- A **company switcher** (choose another company without going back to a list).
- **Tabs**: Sales, Campaigns, and the other company tabs the app already has;
  the current tab is marked by more than colour (weight, underline or icon).

States to design: normal; a company with no records (tabs still shown); the
switcher open with many companies (search / long list); long company names
(wrap or truncate, never clip); Arabic (RTL: the switcher and tabs mirror).

## 4. Screen 2 — sales page

### 4.1 What it shows

The page shows **two kinds of record**, and the design must keep them apart:

| Kind | Source | What it is |
|---|---|---|
| Revenue | `GET /revenue` | A company total (no product) or one product's revenue |
| Sales estimate | `GET /sales-estimates` | A figure for a product, a branch or a number of units |

A sales estimate never feeds a revenue figure (research R4), so the two are
labelled and never added together. For one company, period and basis, a
company-level revenue row is the figure; product rows are not added to it
(research R3).

- **Three separate groups: Reported, Estimated, Observed.** Never a combined
  total, never one sum across groups (FR-014). Each group holds both kinds of
  record, still told apart. An empty group says so; it is
  not hidden and it shows no zero.
- Within each group, one row per record: kind, period, original amount **and**
  currency, base-currency amount (converted at the period's last day,
  research R5), basis, product when present (both kinds), branch / units when
  present (sales estimates only), review state,
  source, and who/when.
- **A count of records that could not be converted** (FR-015), one count
  for each kind of record, visible beside the groups. A record with no rate shows its original amount and a "not
  converted" marker, never a blank base amount and never a zero.
- Row actions for writers: edit, delete, submit for review. An approved row
  follows the approved path: an edit may need a reason and may reopen the
  review, depending on the tenant's policy. **Only an Owner or Admin may delete
  an approved row**, with a reason; an Analyst sees no delete control on it.

### 4.2 States every list must define

| State | What it must say / show |
|---|---|
| Loading | a skeleton or spinner in the list's own space |
| Empty (no records at all) | what is missing and the action that supplies it: "Add the first sales figure" |
| Empty after filters | which filter excluded everything, with a clear-filter action |
| Error | what failed, a retry action, and no raw database text |
| Conflict | a record that two people changed at once: the current server value, the value you tried, and reload / overwrite choices (never a silent overwrite) |
| Refused | the standard refusal for a Field Supervisor |
| Partial conversion | the unconverted count and which rows were not converted |
| Long list | paging (next page) and a stable order |

### 4.3 Filters

| Filter | Revenue | Sales estimates |
|---|---|---|
| Company (from the header) | yes | yes |
| Product | yes | yes |
| Basis | yes | yes |
| Period (granularity and period start, always together) | yes | yes |
| Branch | no | yes |
| Category | yes | no |
| Level (company or product) | yes | no |
| Convertible only | yes | no |

A filter that applies to one kind only must say so. Active filters are shown and
individually removable.

## 5. Screen 3 — the add / edit form

The user first picks which kind of record to add. The kind, the company and, for
revenue, the product cannot change after creation: show them as fixed on edit.

### 5.1 Revenue (`data-model.md` §4)

| Field | Control | Rules the form must show |
|---|---|---|
| Company | fixed from the header (not editable) | — |
| Product | searchable picker, optional | empty means a company total, and the form says so; must belong to the company |
| Period | as in §5.2 | as in §5.2 |
| Amount | decimal input | at most 4 decimals and 18 digits, never rounded; may be negative |
| Currency | ISO-4217 picker, default the tenant base | three capital letters |
| Basis | reported / estimated / observed | the API uses estimated when none is sent; the form always shows the choice |
| Source | as in §5.2 | as in §5.2 |

### 5.2 Sales estimate (`data-model.md` §5)

| Field | Control | Rules the form must show |
|---|---|---|
| Company | fixed from the header (not editable) | — |
| Product | searchable picker, optional | must belong to the company |
| Branch | searchable picker, optional | must belong to the company |
| Period | month / quarter / year picker producing `YYYY`, `YYYY-Qn` or `YYYY-MM` | the only accepted shapes; a bad one is `period_label_invalid` |
| Value | decimal input | 0 or more, at most 4 decimals, never rounded |
| Currency | ISO-4217 picker, default the tenant base | three capital letters |
| Units | decimal input, optional | 0 or more, at most 4 decimals |
| Basis | reported / estimated / observed | **required**, no default |
| Source (method, confidence, source locator) | provenance block | manual only until spec 006 |

**Detail rule**: at least one of product, branch or units. The form must say
why when all three are empty ("a company total with none of these is revenue,
not a sales estimate") and offer to add revenue instead. The API answers
`sales_detail_required`, on create and on update.

### 5.3 States

Form states: create; edit a draft; edit an approved record (the reason field
appears and is required); read-only for a Viewer (no form at all); submitting;
server validation errors per field (including `company_mismatch`,
`period_label_invalid`); a 409 conflict; a network error with retry.

## 6. Bilingual and theme requirements

- Every string comes from `apps/web/messages/{en,ar}.json`; the brief lists no
  copy as final. Both languages are designed, not translated afterwards: Arabic
  layouts are RTL (`dir="rtl"`), numbers and amounts are locale-formatted, and
  the tables mirror (first column at the right).
- Light and dark themes for every screen and every state, built from design
  tokens only (`apps/web/src/styles`).
- Layout uses logical properties (`ms-*`, `me-*`, `start`, `end`) so one
  component serves both directions.
- WCAG AA: contrast in both themes, keyboard reachable, focus visible, form
  labels tied to inputs, and **never colour alone** to mark a basis, a state or
  a conflict (text or icon too).
- No horizontal scroll on a 360 px-wide viewport; tables adapt (stacked rows or
  a scroll container with an accessible name).

## 7. What the product owner is approving

1. The three screens in both languages and both themes, for the states in §4.2
   and §5.
2. How the three basis groups are laid out without inviting a sum.
3. Where the two unconverted counts and the not-converted marker live.
4. How company-level revenue is shown beside product-level revenue, and revenue
   beside sales estimates, so none of them is read as part of a total.
5. How the user picks between revenue and a sales estimate when adding a record.
6. The form's error and conflict presentation.

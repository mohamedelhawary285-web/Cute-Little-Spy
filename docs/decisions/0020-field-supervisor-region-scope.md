# 0020 — A Field Supervisor works in their assigned regions

**Status:** Accepted by the product owner · **Date:** 2026-12-28 · **Decisions:** D77, D78, D79
**Replaces:** the read-only, tenant-wide Field Supervisor of spec `004` (FR-008, SC-008) · **Narrows:** D66
**Closes:** action A31 · **Builds on:** ADR 0002, constitution Principle X
**Built in:** migration `0074_supervisor_scope.sql`

## Context

ADR 0002 limits a Field Supervisor to the regions assigned to them. Spec `004` left that out, because its tables came before assignments could be resolved. Until now a Field Supervisor therefore read every record of the tenant, drafts included, and wrote none.

Most market data has no region. Only branches, their pictures, offers and a region's market share name a place, so one rule cannot cover every table.

## Decision

**1. Who manages regions and assignments (D77).** The Company Owner and Company Admins. The Platform Super Admin may read them and changes nothing. A region may have several supervisors, and a supervisor several regions. Assignments are made one at a time.

**2. What a Field Supervisor reads (D78).**

| Data | Reads |
|---|---|
| Branches, branch pictures, offers for a region or branch, a region's market share | Approved records in their regions and the regions below, and everything they sent in themselves |
| Companies, products, features, prices, product categories, product pictures | Approved records of the whole tenant, to recognise what they see in a store |
| Exchange rates | All of them, as before |
| Revenue, headcount, messaging, reviews, campaigns, offers with no area, market share of a company or product | Nothing |

**3. What a Field Supervisor sends in (D79).** Both field operations and market data.

- They may add a branch, a branch picture, an offer or a region's market share, inside a region assigned to them with "Can submit".
- Each record enters review as `submitted`. It is never a draft.
- They may change only their own record, only after a correction is requested, and only while they still hold its region.
- They delete nothing and approve nothing. Nobody approves their own record, also after a change of role.
- Visits and observations follow the same rules when spec `008` builds them. File import follows them in spec `006`.

## How it is enforced

- Row-level security decides the rows. `app.in_assigned_scope` now covers a branch through its region and the regions above it, as `0004` announced.
- A supervisor has no `INSERT` policy, because a direct insert would create a draft. `app.submit_field_record` and `app.add_stored_picture` store the record, its review entry and its audit entry together.
- A record outside their regions is refused with `out_of_scope` 403. Another tenant's region gets the same answer.
- `app.transition_record` used to let a Field Supervisor submit any draft of the tenant by its id. It no longer does.

## Alternatives considered

| Option | Why not |
|---|---|
| Field operations only | The supervisor could not add a branch or an offer until spec `008` |
| Hide every table without a region | A branch would show without its company's name, and no price could be compared |
| Show others' unapproved records in the region | Work in progress is for reviewers |
| Give prices a region | A change to the data model that nobody has asked for |

## Consequences

- A Field Supervisor without an assignment sees the approved catalogue and no branch.
- In the branch list, "nearest branch of ours" means the nearest one in their regions.
- The screens do not offer these actions to a Field Supervisor yet. The API and the database do.
- The note of a correction request is not readable by a Field Supervisor yet. Spec `008` owns the correction screen and must open it.
- Asking for a correction on someone else's record (spec `005` FR-006) stays with spec `008`.
- The area is checked per record. On a local database with 3,000 branches, a supervisor's list took about 0.9 s and an Analyst's about 0.2 s, while the test suite was also running (2026-12-28). A tenant with many more branches needs a faster check, in a new migration.

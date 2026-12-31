# 0002 — Six-role model with region and store assignment scope

**Status:** **Accepted** · **Date:** 2026-12-02 · **Decision:** D24
**Approved by the product owner on 2026-12-02** as part of plan v2.3 (action **A6**).

## Context

Plan v2.1 and FB-001 used four roles (Owner, Admin, Analyst, Viewer). The approved product
requirements include field staff who visit stores and record observations, and a platform operator
distinct from any tenant. Neither fits the four-role model: field staff need write access to a
small slice of data and must not approve anything, and the operator is not a tenant member at all.

Without an assignment concept, a Field Supervisor would see every store in the tenant, which
defeats the point of the role and exposes competitor data unnecessarily.

## Decision

Six roles: Platform Super Admin, Company Owner, Company Admin, Analyst, Field Supervisor, Viewer.
One role per user per tenant. A permission matrix covers eleven areas and is the normative
reference (`docs/architecture/roles-and-permissions.md`).

Assignment scope is modelled as data: `regions` (with a parent hierarchy) and `user_assignments`
(to a region, a store, or several of each). `locations` gains `region_id`. Scope is resolved by
`app.in_assigned_scope()` and enforced by FastAPI dependencies **and** RLS policies, not by
frontend visibility.

Field Supervisors may submit observations and request corrections. They may never approve, and
may not edit or delete a submission once it is submitted. No role — including Owner — may approve
its own submission.

**Extended 2026-12-28 by ADR 0020:** the same scope now covers market data, for reading and for
sending records in.

## Consequences

- New tables: `regions`, `user_assignments`. New column `locations.region_id`.
- Invitations carry a role and optional pending assignments, applied on acceptance.
- Navigation becomes role-shaped: a Field Supervisor gets a short task-oriented app rather than a
  disabled analyst app.
- Tests grow by a 6 × 11 matrix suite plus scope tests at API and SQL level.
- FB-001's four-role model is superseded; the brief is annotated rather than rewritten.

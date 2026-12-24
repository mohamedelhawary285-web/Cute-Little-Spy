# 0019 — Editors may see a work list on the dashboard

**Status:** Accepted by the product owner · **Date:** 2026-12-24 · **Decision:** D71
**Amends:** constitution Principle V (2.0.0 → 2.1.0) · **Closes:** conflict C21
**Spec:** `015-r2-scope` FR-073; it replaces FR-016a of spec `010` for the dashboard

## Context

Principle V lets only approved records feed a dashboard. The dashboard approved on 24 December 2026 also tells editors how many records await review. Spec `010` had left that number out because of this rule.

## Decision

A dashboard may show a **work list**: how many records wait for an editor, with a way to reach them. It must be:

- shown only to Owners, Admins and Analysts, who may already open those records;
- absent from the answer for everyone else, not only hidden on the screen;
- kept apart from the market figures, and never part of one.

Every market figure still reads approved records only.

## Alternatives considered

| Option | Why not |
|---|---|
| Keep the button and drop the number | Follows the old wording, but an editor cannot see how much waits |
| Leave the rule and note an exception in the spec | A spec may not reinterpret a constitution rule |

## Consequences

- No code changes. `GET /market-summary` already leaves `work` out for a Viewer, and tests check it.
- Comparison, reports, exports and AI retrieval stay on approved records, with no exception.

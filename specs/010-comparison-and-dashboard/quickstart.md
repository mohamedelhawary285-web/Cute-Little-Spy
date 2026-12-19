# Quickstart & Validation — Unified Comparison, Executive Dashboard and Snapshots (spec 010)

**Spec**: [spec.md](./spec.md) · **Plan**: [plan.md](./plan.md) · **Contracts**: [contracts/](./contracts/)

How to bring this feature up from an empty database and prove it works. Implementation detail lives
in `tasks.md` and in the contracts; this file is the run-and-verify guide.

## Prerequisites

| Needed | Why |
|---|---|
| Docker running | the local Supabase stack |
| Specs `004` and `005` implemented | the dimension tables and the `v_approved_*` views every aggregate reads |
| Spec `009` implemented *(optional)* | only the research-project filter scenarios (V9) need it; everything else runs without it |
| `apps/web` (in the repository) | the screen scenarios need it: V13, and V14's Lighthouse figure |
| A seed with two tenants | the isolation scenarios need a second tenant to fail against |

## Setup

```bash
pnpm run db:start                # local Supabase stack
pnpm run db:check                # forward-only migration guard — must be OK, not "could not check"
pnpm run db:reset                # apply every migration + seed
pnpm run db:provision            # re-create api_user, which the reset drops
pnpm run db:test                 # the whole pgTAP suite, this spec's five files included
uv run pytest apps/api           # API gate -- scoped: bare `uv run pytest` fails to collect
uv run pytest apps/worker        # worker gate
pnpm test                        # apps/web unit tests
```

The full gate for this spec is `pnpm run db:verify` (check + reset + provision + pgTAP), `uv run pytest`
scoped to `apps/api` and `apps/worker`, and `pnpm test`. Constitution C14: pnpm only, never `npm`.

### Seed shape the scenarios assume

Two tenants. In tenant **Acme**: our company plus four competitors; each competitor with approved
products, product-features, prices in two currencies, one approved `market_share` row and locations
in two regions; `fx_rates` covering both currencies; and — deliberately — one record per dimension in
each of `draft`, `submitted`, `under_review`, `correction_requested`, `resubmitted` and `rejected`,
plus one approved record belonging to an **archived** company. Tenant **Beta** holds its own
companies and figures and shares nothing.

A separate staging-scale seed of 20 competitors and ~50,000 approved records backs V14.

## Validation scenarios

Each maps to the spec's user stories, requirements and success criteria.

### V1 — Tenant isolation on both new tables (US11 sc.5, FR-021, FR-031, SC-007)

Authenticate as an Acme member and read `analysis_snapshots` and `analysis_snapshot_deps` directly;
confirm no Beta row is visible. Then call `GET /analysis/comparison` with an Acme token and Beta
company ids; confirm 403/404 with no figure, count or filter set in the body. Run the generated
cross-tenant sweep over both routes.

### V2 — The narrowed reader set (US10 sc.4, FR-022)

Read a snapshot as Owner, Admin, Analyst and Viewer — all succeed. As a **Field Supervisor**, both
in and out of assigned scope — both refused, at the API with `role_not_permitted` 403 **and** by RLS
when queried directly. As a non-member and as `anon` — refused. As a member of a **suspended**
tenant — `tenant_suspended` 423.

### V3 — Nothing unapproved reaches a figure (US11 sc.1–2, FR-018, SC-005)

With the pending-record seed in place, call both endpoints and compare every `record_counts` value
against the approved, non-archived population computed independently. They must be equal. Confirm
the archived company's approved record contributes nothing.

### V4 — The comparison itself (US9 sc.1–7, FR-001–FR-013, SC-004)

Select three of the four competitors and confirm: four columns, never the fourth competitor; a
feature the competitor has no record for reads `not_known` and renders distinctly from
`does_not_hold`; prices are in base currency, converted at each record's own effective date; an
above-average competitor's index exceeds 100; presence equals approved locations in the filtered
region **and its descendants**; every figure states its dimension, period, region and record count;
and selecting no competitor yields the named empty state, not an error.

Then confirm SC-004 at **both** levels (amended under **C16**). **Roll-up:** `record_counts.prices`
equals the sum of `figures.prices[*].records`, and `record_counts.presence` the sum of
`figures.presence[*].locations` — checkable from one response, no drill-through needed.
**Drill-through:** activate a figure for **one** company and confirm the row count equals **that
company's own** count (`prices[<id>].records`, `presence[<id>].locations`), not the set-wide
`record_counts` total — comparing against the total will not hold for any multi-company comparison.

### V5 — The KPI set and its role gating (US10 sc.1–3, FR-014–FR-017, FR-016a, research R14)

As an Analyst, confirm nine items, each with its period and `as of` time, each opening the view it
came from with the filter set carried. As a **Viewer**, confirm the body **omits** `review_queue` and
the grid reflows to eight tiles with no gap, placeholder or disabled tile. In **every** role's body,
confirm `review_queue.count` is `null` and that **no field anywhere on either screen carries a count
derived from non-approved records** (FR-016a). Confirm each KPI equals the comparison figure behind
it (FR-017). Remove every approved price and confirm the price KPIs render their named empty state
rather than `0` or `—` (FR-013, SC-010).

### V6 — Invalidation is precise and in-transaction (US12 sc.1, FR-025)

Compute two snapshots: one consuming competitor A, one consuming only competitor B. Approve a
competitor-A price. Inside the same transaction, confirm A's snapshot has `stale_at` set and **B's is
untouched**. Confirm the dependency rows are what made the distinction.

### V7 — A stale figure still answers (US12 sc.2–3, FR-026, SC-006)

With a snapshot stale, call the endpoint: confirm `state: stale`, the **old** figures, the **old**
`computed_at`, and `stale_since` present. Let recomputation run; confirm `state: fresh`, new values,
new `computed_at`, within **60 seconds** of the approval and with no manual action.

### V8 — Idempotence and failure (US12 sc.4–6, FR-027, FR-028, SC-011)

Approve 500 contributing records in one transaction; confirm each affected snapshot is marked stale
**once** and recomputes **once**. Deliver the same recomputation twice; confirm the stored payload is
byte-identical to one run. Force the job to exhaust its attempts; confirm the endpoint still returns
`state: stale` **with figures**, plus `compute_error`, and that the job's status and error are
visible.

Then approve two records concurrently that feed one snapshot and confirm it is stale once, recomputes
once, and reflects both.

### V9 — One filter set, narrowing only (US13, FR-032, FR-033, SC-012)

Change each filter in turn and confirm every figure moves with it. Attach a project containing two of
five competitors, apply the project filter, and confirm the comparison narrows to those two. Add a
user to that project and confirm **nothing** they can read, write or approve has changed (SC-012).
Request the same question **without** the project filter and confirm it is not served from the
project-filtered snapshot — different `filter_hash`, different row.

### V10 — The ten-competitor ceiling (FR-012)

Ten competitors succeed. Eleven returns `comparison_too_many_competitors` 422 with the maximum named,
and the response is **not** truncated to ten.

### V11 — Periods and the tenant timezone (FR-002a, R9)

Each granularity resolves against `tenants.timezone`. A `period_start` that is not the first day of
its period is refused with `analysis_period_invalid`. Set a tenant's timezone to an invalid value and
confirm `validation_failed` 422 with `errors: [{field: "timezone", code: "invalid"}]`. Confirm a period boundary resolves in the tenant's timezone,
not UTC.

### V12 — Cold request and the inline bound (FR-030, SC-013)

Ask a question with no stored figure at the 20-competitor / 50,000-record volume: confirm computed
figures within **5 seconds**. Then force the aggregate past the bound and confirm `state: computing`
with `figures: null`, that no request is held longer than 5 seconds, and that the figure arrives on a
subsequent read.

### V13 — Arabic, direction and themes (US14, FR-034–FR-036, SC-008)

Render both screens in English/light, English/dark, Arabic/light and Arabic/dark. Confirm every
string comes from a translation file, the layout mirrors with no per-component override, axis and
column order follow the reading direction, numbers and dates are locale-formatted, every colour comes
from the tokens, and no label is clipped or overlapping. Run axe-core on **both** themes for zero
serious findings.

### V14 — Performance at scale (SC-001, SC-002, SC-003, SC-013)

Against the 20-competitor / 50,000-record seed: dashboard readable in **under 2 s**; a six-company
comparison in **under 2 s**; **95%** of repeat readings of an unchanged question in **under 1 s**;
a first-time question within **5 s**. Lighthouse: dashboard LCP < 2.5 s.

### V15 — A figure read writes no audit row (FR-037, research R15)

Read both endpoints repeatedly and confirm **no** `audit_log` row is written. The positive half of
FR-037 — auditing exports and drill-through disclosures — belongs to specs `012` and `004` and is not
asserted here.

## Definition of Done for this spec

Per the constitution's Development Workflow, all of:

- [ ] Every acceptance scenario of User Stories 9–14 passes in E2E tests, in **both** `en` and `ar`
- [ ] The five pgTAP files pass: `200_analysis_snapshots`, `201_analysis_invalidation`,
      `202_analysis_approved_only`, `203_analysis_reader_set`, `204_analysis_filter_hash`
- [ ] `020_rls_coverage` still passes with both new tables present
- [ ] The role matrix and the generated cross-tenant sweep pass over both new routes
- [ ] `pnpm run db:verify`, `uv run pytest apps/api`, `uv run pytest apps/worker` and `pnpm test` all green
- [ ] k6 meets SC-001, SC-002, SC-003 and SC-013; Lighthouse meets LCP < 2.5 s
- [ ] axe-core: WCAG 2.1 AA, zero serious, on both themes
- [ ] Both operations promoted from `draft` to `stable` in the same pull request that freezes them
      into `contracts/`, with `contracts/stable.txt` and `contracts/CHANGELOG.md` updated
- [ ] `/speckit-converge` reports no unbuilt work; docs and translations updated
- [ ] **No non-approved figure on either screen** — `review_queue.count` is `null` in every role's
      response, FR-016a holds, and no exemption from Principle V is claimed anywhere in this spec

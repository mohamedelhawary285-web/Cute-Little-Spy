# 0015 — Recharts for spec 015 as well: a second recorded exception, not a new default

**Status:** **Accepted** · **Date:** 2026-12-21 · **Decision:** D58 · **Closes:** C13 (reopened by spec 015 research R3)
**Specs:** `010-comparison-and-dashboard` (R11), `015-r2-scope` (R3) · **Architecture:** `docs/architecture/frontend.md` §1

Taken by the product owner on 2026-12-21: *"approve Recharts for spec 015 as well, consistent with
spec 010's local exception. Record it as a decision/ADR and close C13."*

Note, 2026-12-23: spec 015 was rewritten on 2026-12-22. "R3" and "S2–S5" in this record refer to
the earlier draft. The chart decision is now research R10.

## Context

C13 was resolved on 11 Dec as option (c): Recharts is an explicit **spec-010-local** exception under
spec 010's R11, Apache ECharts stays the architecture default in `frontend.md` §1, and "a **second**
spec wanting Recharts reopens C13 rather than quietly widening it". Spec 015 (R2 scope) needs line,
area and scatter charts for S2–S5, so its research R3 reopened C13 as the rule required, recommending
that Recharts become the **project** library and that `frontend.md` §1 change from ECharts to Recharts.
Until answered, every task marked ⛔C13 in spec 015 (T026, T027, T051 and T061 in the earlier draft; now T046 and T056) was blocked.

## Decision

1. **Spec 015 uses Recharts**, under the same terms as spec 010: a recorded, spec-scoped exception.
   The pin is the one A24 already confirmed, `recharts@3.11.3` with `react-is` at React's major.
2. **The exception is widened by this decision, not by precedent.** The rule that a further spec
   wanting Recharts reopens the question stays in force for every spec after 015.
3. **`frontend.md` §1 keeps Apache ECharts as the named architecture default.** R3's broader
   recommendation — Recharts project-wide, §1, §3 and §3a rewritten — is **not** adopted here.
4. **C13 is closed.** The ⛔C13 tasks in spec 015 are unblocked.

## Consequences

- One chart library ships in the product (Recharts, in 010 and 015), so the "two RTL wrappers, two
  theme palettes, two bundles" cost C13 was raised against does not arise. Spec 015 reuses spec 010's
  Recharts RTL and theme handling; it does not build a second set.
- **ECharts is now a default that no shipped spec uses.** That is accepted for now, and it is the
  thing the next reopening should settle: the third spec that wants charts either adopts ECharts
  (and pays for a second library) or prompts the project-wide decision R3 recommended. Recorded here
  so the gap between the architecture text and the code is visible rather than discovered.
- Spec 015's chart work (`specs/015-r2-scope/tasks.md` T046 and T056) is unblocked by recording C13 as **decided**.

## Alternatives considered

- **Recharts project-wide (R3's recommendation).** Not chosen by the product owner at this time;
  remains available as the next step.
- **ECharts for spec 015, Recharts kept in 010.** Rejected in R3: two libraries in one product.
- **Migrate spec 010 to ECharts.** Rejected in R3: rework of shipped, RTL-verified screens for no
  user gain.

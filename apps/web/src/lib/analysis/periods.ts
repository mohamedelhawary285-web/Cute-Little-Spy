/**
 * Period arithmetic and the competitor ceiling, in a module with NO
 * `'use client'` directive.
 *
 * WHY THIS FILE EXISTS. These three values used to live in
 * `components/analysis/comparison-filters.tsx`, which is client-marked. Every
 * named export of a client-marked module is a CLIENT REFERENCE, not the
 * function itself, so calling one during a server render throws:
 *
 *   Attempted to call periodStarts() from the server but periodStarts is on
 *   the client. It's not possible to invoke a client function from the server.
 *
 * The comparison page is a Server Component and calls `periodStarts` to default
 * the period when the URL carries none, so `/[locale]/app/comparison` -- the
 * screen's own entry URL -- returned HTTP 500 until this split. Nothing caught
 * it: the route is `f (Dynamic)`, so `next build` never renders it; `tsc` sees
 * an ordinary function signature; and the vitest suite imports the module in a
 * client environment where the call is legitimate.
 *
 * Keep this module free of React, hooks, and `'use client'`. Anything the
 * server and the filter bar must BOTH use belongs here, not there.
 */

export type Granularity = 'month' | 'quarter' | 'year'

/** FR-012: the comparison accepts at most ten competitors beside the own company. */
export const MAX_COMPETITORS = 10

/** Whole-period starts, most recent first, for a granularity. */
export function periodStarts(
  granularity: Granularity,
  today: Date,
  count = 12
): string[] {
  const starts: string[] = []
  const cursor = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), 1))

  for (let i = 0; i < count; i += 1) {
    let year = cursor.getUTCFullYear()
    let month = cursor.getUTCMonth()

    if (granularity === 'year') {
      year -= i
      month = 0
    } else if (granularity === 'quarter') {
      month -= i * 3
    } else {
      month -= i
    }

    // Date.UTC normalises negative/overflowing months itself, but the
    // quarter month must first snap to the period's OWN start.
    if (granularity === 'quarter') {
      month = Math.floor(month / 3) * 3
    }

    const date = new Date(Date.UTC(year, month, 1))
    starts.push(date.toISOString().slice(0, 10))
  }

  return starts
}

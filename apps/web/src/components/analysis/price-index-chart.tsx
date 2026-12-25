'use client'

import { useCallback, useEffect, useRef, useState } from 'react'

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from 'recharts'

import { useReducedMotion } from '@/lib/use-reduced-motion'

/**
 * The price index chart (ui-contract §7, research R11): one bar per company,
 * our company first, index against the comparison set's average (100).
 *
 * Series colours come from the CSS custom properties (`--chart-own`,
 * `--chart-competitor`, `--chart-grid`, `--chart-label`) so ONE chart
 * definition serves both themes (D47, FR-035) — Recharts accepts `var(…)`
 * fills because it renders SVG with DOM text, which is also why Arabic
 * labels inherit `dir` and the font stack from the document instead of
 * needing a library-specific shaper (R11's whole rationale).
 *
 * The reading direction drives the axis: XAxis `reversed` and the YAxis
 * orientation flip with `dir` (FR-036). Every label arrives translated as a
 * prop — no hard-coded chart text (Principle IV).
 */

export type IndexDatum = {
  id: string
  name: string
  /** The company's price index; null when it has no approved price in the period. */
  index: number | null
  isOwn: boolean
}

export type IndexChartLabels = {
  heading: string
  axisLabel: string
}

export function PriceIndexChart({
  data,
  dir,
  labels
}: {
  data: IndexDatum[]
  dir: 'ltr' | 'rtl'
  labels: IndexChartLabels
}) {
  // Our company first, then the competitors by name — the same order the
  // matrix and the price table use, so the three figures read as one screen.
  const rows = [...data]
    .sort((a, b) => Number(b.isOwn) - Number(a.isOwn) || a.name.localeCompare(b.name))
    .filter((row) => row.index !== null)

  // Recharts grows the bars frame by frame from JavaScript, and Playwright's
  // `animations: 'disabled'` cannot stop a JS-driven animation — a screenshot
  // taken mid-grow captures bars at half height. So the chart honours the
  // user's `prefers-reduced-motion` setting instead (WCAG 2.3.3): when it
  // matches, the bars render at their final geometry in one commit. Passing
  // `false` explicitly (rather than Recharts' `'auto'`) makes that behaviour
  // ours to guarantee, not a library default we would have to keep verifying.
  const reducedMotion = useReducedMotion()
  const animated = !reducedMotion

  // `data-chart-ready` marks the figure as SETTLED for the visual suite: the
  // bars are in the DOM at their final geometry with no animation pending.
  // The attribute is ALWAYS present: `"false"` while the figure is still
  // pending, `"true"` once settled — a spec locator that matches pending
  // figures, so a wait can never be skipped by the chart not having rendered
  // yet. (An empty chart starts ready, so `"false"` is never a resting state.)
  //
  // With the animation inactive the bars are final the moment they exist, so
  // a MutationObserver on the chart's own subtree fires the signal when the
  // bar layer appears — which is also the point where Recharts'
  // `ResponsiveContainer` has measured its parent, because the chart renders
  // nothing at all before that measurement (its initial size is -1x-1).
  // Event-driven, never a wait for time. With the animation active the bars
  // exist from the first frame at height 0, so the observer is not enough;
  // `onAnimationEnd` — called by Recharts when the JS animation completes —
  // sets the signal there instead.
  const [ready, setReady] = useState(rows.length === 0)
  const chartRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (ready || animated) {
      return
    }
    const root = chartRef.current
    if (!root) {
      return
    }
    const settled = () => {
      if (!root.querySelector('.recharts-bar-rectangle')) {
        return false
      }
      setReady(true)
      return true
    }
    if (settled()) {
      return
    }
    const observer = new MutationObserver(() => {
      if (settled()) {
        observer.disconnect()
      }
    })
    observer.observe(root, { childList: true, subtree: true })
    return () => observer.disconnect()
  }, [ready, animated])

  // A stable identity: Recharts re-creates its animation whenever the
  // `onAnimationEnd` prop changes identity, so an inline arrow here would
  // cancel and restart the grow-in on every re-render of this component.
  const handleAnimationEnd = useCallback(() => setReady(true), [])

  return (
    <figure className="rounded-lg border bg-card p-md" data-chart-ready={ready ? 'true' : 'false'}>
      <figcaption className="mb-sm text-sm font-semibold text-foreground">
        {labels.heading}
        {/* What the numbers mean, as text and not turned along the axis, where
            it ran over the values. */}
        <span className="block text-xs font-normal text-muted-foreground">{labels.axisLabel}</span>
      </figcaption>
      {rows.length === 0 ? null : (
        <div ref={chartRef} className="h-72 w-full" dir={dir}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={rows}
              // No horizontal margin: Recharts' margin API is physical
              // (left/right), which this project's ESLint rule rightly bans —
              // the figure's own padding provides the breathing room instead,
              // so the chart definition carries no direction-ful property at
              // all. Direction is handled by the axis props.
              margin={{ top: 8, bottom: 8 }}
            >
              <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
              <XAxis
                dataKey="name"
                reversed={dir === 'rtl'}
                tick={{ fill: 'var(--chart-label)', fontSize: 'var(--token-font-size-xs)' }}
                axisLine={{ stroke: 'var(--chart-grid)' }}
                tickLine={false}
              />
              <YAxis
                orientation={dir === 'rtl' ? 'right' : 'left'}
                // `end` in both directions: an SVG text anchor follows the reading
                // direction, so Recharts' own `start` draws the numbers over the axis in
                // Arabic.
                tick={{
                  fill: 'var(--chart-label)',
                  fontSize: 'var(--token-font-size-xs)',
                  textAnchor: 'end'
                }}
                axisLine={{ stroke: 'var(--chart-grid)' }}
                tickLine={false}
              />
              <Tooltip
                cursor={{ fill: 'var(--muted)' }}
                contentStyle={{
                  background: 'var(--card)',
                  border: 'thin solid var(--input)',
                  borderRadius: 'var(--token-radius-md)',
                  color: 'var(--foreground)'
                }}
              />
              <ReferenceLine y={100} stroke="var(--chart-grid)" strokeDasharray="4 4" />
              <Bar
                dataKey="index"
                radius={4}
                isAnimationActive={animated ? 'auto' : false}
                onAnimationEnd={handleAnimationEnd}
              >
                {rows.map((row) => (
                  <Cell
                    key={row.id}
                    // We are solid and competitors are outlined (ui-contract §4).
                    fill={row.isOwn ? 'var(--chart-own)' : 'var(--card)'}
                    stroke={row.isOwn ? 'var(--chart-own)' : 'var(--chart-competitor)'}
                    strokeWidth={2}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </figure>
  )
}

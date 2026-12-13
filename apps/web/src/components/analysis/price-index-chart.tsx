'use client'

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

  return (
    <figure className="rounded-lg border bg-card p-md">
      <figcaption className="mb-sm text-sm font-medium text-foreground">
        {labels.heading}
      </figcaption>
      {rows.length === 0 ? null : (
        <div style={{ width: '100%', height: 280 }} dir={dir}>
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
                tick={{ fill: 'var(--chart-label)', fontSize: 12 }}
                axisLine={{ stroke: 'var(--chart-grid)' }}
                tickLine={false}
              />
              <YAxis
                orientation={dir === 'rtl' ? 'right' : 'left'}
                label={{
                  value: labels.axisLabel,
                  angle: -90,
                  position: 'insideStart'
                }}
                tick={{ fill: 'var(--chart-label)', fontSize: 12 }}
                axisLine={{ stroke: 'var(--chart-grid)' }}
                tickLine={false}
              />
              <Tooltip
                cursor={{ fill: 'var(--muted)' }}
                contentStyle={{
                  background: 'var(--card)',
                  border: '1px solid var(--border)',
                  borderRadius: 'var(--radius-md)',
                  color: 'var(--foreground)'
                }}
              />
              <ReferenceLine y={100} stroke="var(--chart-grid)" strokeDasharray="4 4" />
              <Bar dataKey="index" radius={4}>
                {rows.map((row) => (
                  <Cell
                    key={row.id}
                    fill={row.isOwn ? 'var(--chart-own)' : 'var(--chart-competitor)'}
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

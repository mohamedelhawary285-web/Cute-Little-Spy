'use client'

import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type DotItemDotProps,
  type LabelProps
} from 'recharts'

import { formatAmount, formatDay, formatMonth } from '@/lib/records/format'

export type PricePoint = { day: string; amount: string }

/** Up to this many prices each one is labelled; beyond it only the last is. */
const LABEL_ALL = 6
const MONTHS = 5
const DAY = 86_400_000

const at = (day: string) => Date.parse(`${day}T00:00:00Z`)

/** The first of some months in the range, so the axis reads as a calendar. */
export function monthTicks(from: number, to: number): number[] {
  const first = new Date(from)
  const all: number[] = []
  for (let m = 1; ; m++) {
    const time = Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + m, 1)
    if (time > to) break
    all.push(time)
  }
  const every = Math.ceil(all.length / MONTHS)
  return all.filter((_, i) => i % every === 0)
}

/**
 * A product's price over time (research R10): a step line, because a price
 * holds until the next one starts. It is drawn on to today, and the table
 * below it has the same values.
 *
 * `points` are oldest first and in one currency.
 */
export function PriceHistoryChart({
  points,
  currency,
  today,
  locale,
  dir,
  isOwn,
  labels
}: {
  points: PricePoint[]
  currency: string
  today: string
  locale: string
  dir: 'ltr' | 'rtl'
  isOwn: boolean
  labels: { heading: string; note: string; price: string }
}) {
  const rows = points.map((p) => ({ time: at(p.day), amount: Number(p.amount), text: p.amount }))
  const last = rows.at(-1)
  if (!last) return null
  const end = Math.max(last.time, at(today))
  const data = end > last.time ? [...rows, { ...last, time: end }] : rows
  const start = rows[0]!.time
  // Room for the first ring and the last label. The axis is wider than the
  // line because Recharts' own padding is physical (left/right).
  const room = Math.max((end - start) * 0.04, DAY)
  const ticks = monthTicks(start, end)
  const money = (text: string) => formatAmount(locale, text, currency)
  const tick = { fill: 'var(--chart-label)', fontSize: 'var(--token-font-size-xs)' }

  function label({ x, y, index }: LabelProps & { index?: number }) {
    const row = rows[index ?? -1]
    if (!row || (rows.length > LABEL_ALL && row !== last)) return <g />
    return (
      <text
        x={Number(x)}
        y={Number(y)}
        dx={dir === 'rtl' ? -8 : 8}
        dy={-10}
        direction="ltr"
        textAnchor={dir === 'rtl' ? 'end' : 'start'}
        fill="var(--foreground)"
        style={{ fontSize: 'var(--token-font-size-xs)' }}
      >
        {money(row.text)}
      </text>
    )
  }

  return (
    <figure className="price-history">
      <figcaption>
        <h2 className="text-lg font-semibold">{labels.heading}</h2>
        <p className="text-sm text-muted-foreground">{labels.note}</p>
      </figcaption>
      <div className="mt-4 h-72 w-full" dir={dir}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 28, bottom: 8 }}>
            <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
            <XAxis
              dataKey="time"
              type="number"
              scale="time"
              domain={[start - room, end + room * 3]}
              ticks={ticks.length ? ticks : [start]}
              tickFormatter={(time: number) =>
                ticks.length ? formatMonth(locale, time) : formatDay(locale, points[0]!.day)
              }
              reversed={dir === 'rtl'}
              tick={tick}
              axisLine={{ stroke: 'var(--chart-grid)' }}
              tickLine={false}
            />
            <YAxis
              domain={['auto', 'auto']}
              orientation={dir === 'rtl' ? 'right' : 'left'}
              // `end` in both directions, as in price-index-chart.tsx.
              tick={{ ...tick, textAnchor: 'end' }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              cursor={{ stroke: 'var(--chart-label)' }}
              isAnimationActive={false}
              labelFormatter={(time) =>
                formatDay(locale, new Date(Number(time)).toISOString().slice(0, 10))
              }
              formatter={(_value, _name, item) => [
                `${currency}\u00a0${money((item.payload as { text: string }).text)}`,
                labels.price
              ]}
              contentStyle={{
                background: 'var(--card)',
                border: 'thin solid var(--input)',
                borderRadius: 'var(--token-radius-md)',
                color: 'var(--foreground)'
              }}
              itemStyle={{ color: 'var(--foreground)' }}
            />
            <Line
              type="stepAfter"
              dataKey="amount"
              stroke={isOwn ? 'var(--chart-own)' : 'var(--chart-competitor)'}
              strokeWidth={2}
              isAnimationActive={false}
              label={label}
              dot={(dot: DotItemDotProps) =>
                dot.index < rows.length ? (
                  <circle
                    key={dot.index}
                    cx={dot.cx}
                    cy={dot.cy}
                    r={5}
                    // We are solid; competitors are outlined (ui-contract §4).
                    fill={isOwn ? 'var(--chart-own)' : 'var(--background)'}
                    stroke={isOwn ? 'var(--chart-own)' : 'var(--chart-competitor)'}
                    strokeWidth={2}
                  />
                ) : (
                  <g key="today" />
                )
              }
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  )
}

'use client'

import { useId, useState, type ChangeEvent } from 'react'

import { usePathname, useRouter } from '@/i18n/navigation'
import { cn } from '@/lib/utils'

/**
 * The filter bar (ui-contract §2): one control set, applied to every figure
 * at once (FR-002). The bar's state IS the URL — a submit navigates with the
 * new query, and the Server Component re-renders with the new filter set, so
 * a screenshot of the address carries the same provenance as the screen.
 *
 * The competitor ceiling is enforced IN THE CONTROL (FR-012): the eleventh
 * selection is refused with the maximum named, so the user never submits a
 * request the API would 422. The refusal is asserted in
 * `__tests__/comparison-filters.test.tsx`.
 *
 * The period picker can only land on a whole period (FR-002a): it offers
 * whole-period starts computed by `periodStarts`, never a free date input.
 *
 * The company options arrive as a prop. The full tenant list is the
 * directory routes' to serve (spec 004's read paths); until they land the
 * page passes the companies the current comparison knows, which is exactly
 * the set a returning user can add to or remove from. Presentational
 * completeness is not faked with a dead dropdown.
 */

export type Granularity = 'month' | 'quarter' | 'year'

export type FilterCompanyOption = {
  id: string
  name: string
  isOwn: boolean
  archived: boolean
}

export type FilterValues = {
  competitorIds: string[]
  granularity: Granularity
  periodStart: string
  regionId: string | null
  productCategoryId: string | null
  projectId: string | null
}

export type FilterLabels = {
  heading: string
  competitors: string
  competitorsMax: (max: number) => string
  granularity: string
  month: string
  quarter: string
  year: string
  periodStart: string
  apply: string
}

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

export function ComparisonFilters({
  companies,
  values,
  labels
}: {
  companies: FilterCompanyOption[]
  values: FilterValues
  labels: FilterLabels
}) {
  const pathname = usePathname()
  const router = useRouter()
  const ceilingId = useId()

  const [selected, setSelected] = useState<string[]>(values.competitorIds)
  const [granularity, setGranularity] = useState<Granularity>(values.granularity)
  const [periodStart, setPeriodStart] = useState(values.periodStart)
  const [ceiling, setCeiling] = useState(false)

  const selectable = companies.filter((company) => !company.isOwn)
  const periods = periodStarts(granularity, new Date())

  function toggleCompetitor(event: ChangeEvent<HTMLInputElement>) {
    const id = event.target.value
    const alreadySelected = selected.includes(id)

    if (!alreadySelected && selected.length >= MAX_COMPETITORS) {
      // Refused in the control, with the maximum named (FR-012): the box
      // stays unchecked and the API never sees the eleventh id.
      setCeiling(true)
      return
    }

    setCeiling(false)
    setSelected(
      alreadySelected ? selected.filter((entry) => entry !== id) : [...selected, id]
    )
  }

  function apply(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()

    const params = new URLSearchParams()
    for (const id of selected) {
      params.append('competitor_ids', id)
    }
    params.set('granularity', granularity)
    params.set('period_start', periodStart)
    if (values.regionId) params.set('region_id', values.regionId)
    if (values.productCategoryId) params.set('product_category_id', values.productCategoryId)
    if (values.projectId) params.set('project_id', values.projectId)

    const query = params.toString()
    router.push(query ? `${pathname}?${query}` : pathname)
  }

  const granularityOptions: Array<{ value: Granularity; label: string }> = [
    { value: 'month', label: labels.month },
    { value: 'quarter', label: labels.quarter },
    { value: 'year', label: labels.year }
  ]

  return (
    <form
      onSubmit={apply}
      aria-labelledby="filters-heading"
      className="flex flex-col gap-md rounded-lg border bg-card p-md"
    >
      <h2 id="filters-heading" className="text-sm font-medium text-foreground">
        {labels.heading}
      </h2>

      <fieldset className="flex flex-col gap-xs">
        <legend className="mb-xs text-xs text-muted-foreground">
          {labels.competitors}
        </legend>
        {selectable.length === 0 ? null : (
          <ul className="flex flex-wrap gap-sm">
            {selectable.map((company) => (
              <li key={company.id}>
                <label className="flex items-center gap-xs text-sm">
                  <input
                    type="checkbox"
                    value={company.id}
                    checked={selected.includes(company.id)}
                    onChange={toggleCompetitor}
                    className="size-4 accent-(--color-primary)"
                  />
                  <span className={cn(company.archived && 'text-muted-foreground line-through')}>
                    {company.name}
                  </span>
                </label>
              </li>
            ))}
          </ul>
        )}
        {ceiling ? (
          <p id={ceilingId} role="alert" className="text-sm text-destructive">
            {labels.competitorsMax(MAX_COMPETITORS)}
          </p>
        ) : null}
      </fieldset>

      <fieldset className="flex flex-wrap items-center gap-md">
        <legend className="mb-xs text-xs text-muted-foreground">
          {labels.granularity}
        </legend>
        {granularityOptions.map((option) => (
          <label key={option.value} className="flex items-center gap-xs text-sm">
            <input
              type="radio"
              name="granularity"
              value={option.value}
              checked={granularity === option.value}
              onChange={() => {
                setGranularity(option.value)
                const [first] = periodStarts(option.value, new Date())
                setPeriodStart(first ?? periodStart)
              }}
              className="size-4 accent-(--color-primary)"
            />
            <span>{option.label}</span>
          </label>
        ))}
      </fieldset>

      <label className="flex items-center gap-sm text-sm">
        <span className="text-xs text-muted-foreground">{labels.periodStart}</span>
        <select
          value={periods.includes(periodStart) ? periodStart : periods[0]}
          onChange={(event) => setPeriodStart(event.target.value)}
          className="rounded-md border bg-background px-sm py-xs text-sm"
        >
          {periods.map((period) => (
            <option key={period} value={period}>
              {period}
            </option>
          ))}
        </select>
      </label>

      <button
        type="submit"
        className="w-fit rounded-md bg-primary px-md py-xs text-sm text-primary-foreground"
      >
        {labels.apply}
      </button>
    </form>
  )
}

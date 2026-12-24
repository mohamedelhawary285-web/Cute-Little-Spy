'use client'

import { useId, useState, type ChangeEvent } from 'react'

import { usePathname, useRouter } from '@/i18n/navigation'
import { MAX_COMPETITORS, periodStarts, type Granularity } from '@/lib/analysis/periods'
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

// Re-exported as a TYPE only. Types are erased, so a server importer gets
// nothing at runtime; re-exporting the VALUES here would recreate the client
// reference this split exists to remove.
export type { Granularity }

export type FilterCompanyOption = {
  id: string
  name: string
  isOwn: boolean
  archived: boolean
}

export type FilterSelectOption = {
  id: string
  name: string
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
  // A STRING, not (max: number) => string. React cannot serialize an
  // ordinary server-created function as a Client Component prop, and the
  // ceiling is a constant both sides already know, so the caller formats it.
  competitorsMax: string
  granularity: string
  month: string
  quarter: string
  year: string
  periodStart: string
  apply: string
  region?: string
  allRegions?: string
  category?: string
  allCategories?: string
  project?: string
  noProject?: string
  projectNarrows?: string
  // One interaction for the whole competitor set (SC-009: a three-competitor
  // comparison from the landing view in three interactions). Capped at the
  // same ceiling as individual selection.
  selectAll?: string
  // Shown INSTEAD of the checkbox list when no competitor option exists, so
  // the control says why it is empty rather than rendering a bare legend.
  directoryPending?: string
}

export function ComparisonFilters({
  companies,
  regions = [],
  categories = [],
  projects = [],
  values,
  labels
}: {
  companies: FilterCompanyOption[]
  regions?: FilterSelectOption[]
  categories?: FilterSelectOption[]
  projects?: FilterSelectOption[]
  values: FilterValues
  labels: FilterLabels
}) {
  const pathname = usePathname()
  const router = useRouter()
  const ceilingId = useId()

  const [selected, setSelected] = useState<string[]>(values.competitorIds)
  const [granularity, setGranularity] = useState<Granularity>(values.granularity)
  const [periodStart, setPeriodStart] = useState(values.periodStart)
  const [regionId, setRegionId] = useState(values.regionId ?? '')
  const [productCategoryId, setProductCategoryId] = useState(values.productCategoryId ?? '')
  const [projectId, setProjectId] = useState(values.projectId ?? '')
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
    setSelected(alreadySelected ? selected.filter((entry) => entry !== id) : [...selected, id])
  }

  // The same capped set `toggleAll` can actually select: comparing against
  // every option would leave the box unchecked at eleven companies (ten are
  // selected), so a second activation could never clear the selection.
  const capped = selectable.slice(0, MAX_COMPETITORS)
  const allSelected = capped.length > 0 && capped.every((company) => selected.includes(company.id))

  function toggleAll(event: ChangeEvent<HTMLInputElement>) {
    if (!event.target.checked) {
      setSelected([])
      setCeiling(false)
      return
    }
    setSelected(capped.map((company) => company.id))
    setCeiling(selectable.length > MAX_COMPETITORS)
  }

  function apply(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()

    const params = new URLSearchParams()
    for (const id of selected) {
      params.append('competitor_ids', id)
    }
    params.set('granularity', granularity)
    params.set('period_start', periodStart)
    if (regionId) params.set('region_id', regionId)
    if (productCategoryId) params.set('product_category_id', productCategoryId)
    if (projectId) params.set('project_id', projectId)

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
      <h2 id="filters-heading" className="text-sm font-semibold text-foreground">
        {labels.heading}
      </h2>

      <fieldset className="flex flex-col gap-xs">
        <legend className="mb-xs text-xs text-muted-foreground">{labels.competitors}</legend>
        {labels.selectAll && selectable.length > 1 ? (
          <label className="flex items-center gap-xs text-sm">
            <input
              type="checkbox"
              checked={allSelected}
              onChange={toggleAll}
              className="size-4 accent-primary"
            />
            <span>{labels.selectAll}</span>
          </label>
        ) : null}
        {selectable.length === 0 ? (
          // An empty option list is a STATE, not an absence. Rendering `null`
          // here left a legend with nothing under it: the reader cannot tell a
          // tenant with no tracked competitors from a screen that failed to
          // load them, and on the dashboard -- which has no company list to
          // pass, because no endpoint serves one yet -- that silent gap was
          // every visit. T038's note settled the principle for this control
          // already: a dead dropdown is worse than an honest one.
          <p className="text-sm text-muted-foreground">{labels.directoryPending}</p>
        ) : (
          <ul className="flex flex-wrap gap-sm">
            {selectable.map((company) => (
              <li key={company.id}>
                <label className="flex items-center gap-xs text-sm">
                  <input
                    type="checkbox"
                    value={company.id}
                    checked={selected.includes(company.id)}
                    onChange={toggleCompetitor}
                    className="size-4 accent-primary"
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
            {labels.competitorsMax}
          </p>
        ) : null}
      </fieldset>

      <fieldset className="flex flex-wrap items-center gap-md">
        <legend className="mb-xs text-xs text-muted-foreground">{labels.granularity}</legend>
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
              className="size-4 accent-primary"
            />
            <span>{option.label}</span>
          </label>
        ))}
      </fieldset>

      <div className="grid gap-md md:grid-cols-2 xl:grid-cols-4">
        <label className="flex flex-col gap-xs text-sm">
          <span className="text-xs text-muted-foreground">{labels.periodStart}</span>
          <select
            value={periods.includes(periodStart) ? periodStart : periods[0]}
            onChange={(event) => setPeriodStart(event.target.value)}
            className="rounded-md border border-input bg-background px-sm py-xs text-sm"
          >
            {periods.map((period) => (
              <option key={period} value={period}>
                {period}
              </option>
            ))}
          </select>
        </label>

        {labels.region ? (
          <label className="flex flex-col gap-xs text-sm">
            <span className="text-xs text-muted-foreground">{labels.region}</span>
            <select
              value={regionId}
              onChange={(event) => setRegionId(event.target.value)}
              className="rounded-md border border-input bg-background px-sm py-xs text-sm"
            >
              <option value="">{labels.allRegions ?? ''}</option>
              {regions.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.name}
                </option>
              ))}
            </select>
          </label>
        ) : null}

        {labels.category ? (
          <label className="flex flex-col gap-xs text-sm">
            <span className="text-xs text-muted-foreground">{labels.category}</span>
            <select
              value={productCategoryId}
              onChange={(event) => setProductCategoryId(event.target.value)}
              className="rounded-md border border-input bg-background px-sm py-xs text-sm"
            >
              <option value="">{labels.allCategories ?? ''}</option>
              {categories.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.name}
                </option>
              ))}
            </select>
          </label>
        ) : null}

        {labels.project ? (
          <label className="flex flex-col gap-xs text-sm">
            <span className="text-xs text-muted-foreground">{labels.project}</span>
            <select
              value={projectId}
              onChange={(event) => setProjectId(event.target.value)}
              className="rounded-md border border-input bg-background px-sm py-xs text-sm"
            >
              <option value="">{labels.noProject ?? ''}</option>
              {projects.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.name}
                </option>
              ))}
            </select>
            {projectId && labels.projectNarrows ? (
              <span className="text-xs text-muted-foreground">{labels.projectNarrows}</span>
            ) : null}
          </label>
        ) : null}
      </div>

      <button
        type="submit"
        className="w-fit rounded-md bg-primary px-md py-xs text-sm text-primary-foreground"
      >
        {labels.apply}
      </button>
    </form>
  )
}

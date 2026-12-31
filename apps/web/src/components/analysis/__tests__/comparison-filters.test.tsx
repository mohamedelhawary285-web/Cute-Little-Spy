import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { MAX_COMPETITORS, periodStarts } from '@/lib/analysis/periods'

import {
  ComparisonFilters,
  type FilterCompanyOption,
  type FilterLabels
} from '../comparison-filters'

/**
 * T040, the filter half: the competitor control refuses an ELEVENTH
 * selection, with the maximum named (ui-contract §2, FR-012) — so the user
 * never submits a request the API would answer 422. Also: the period picker
 * can only land on a whole period (FR-002a).
 */

vi.mock('@/i18n/navigation', () => ({
  usePathname: () => '/en/app/comparison',
  useRouter: () => ({ push })
}))

const push = vi.fn()

const labels: FilterLabels = {
  heading: 'Filters',
  competitors: 'Competitors',
  competitorsMax: `At most ${MAX_COMPETITORS} competitors — remove one first`,
  granularity: 'Granularity',
  month: 'Month',
  quarter: 'Quarter',
  year: 'Year',
  periodStart: 'Period',
  apply: 'Apply',
  selectAll: 'Select all competitors'
}

const companies: FilterCompanyOption[] = Array.from({ length: 12 }, (_, index) => ({
  id: `company-${index}`,
  name: `Company ${index}`,
  isOwn: index === 0,
  archived: false
}))

function renderFilters(selected: string[] = [], list: FilterCompanyOption[] = companies) {
  render(
    <ComparisonFilters
      companies={list}
      values={{
        competitorIds: selected,
        granularity: 'month',
        periodStart: '2026-12-01',
        regionId: null,
        productCategoryId: null,
        projectId: null
      }}
      labels={labels}
    />
  )
}

beforeEach(() => {
  cleanup()
  push.mockClear()
})

describe('the competitor ceiling', () => {
  it('refuses the eleventh selection and names the maximum', () => {
    renderFilters(Array.from({ length: MAX_COMPETITORS }, (_, index) => `company-${index + 1}`))

    // Ten are already selected; the eleventh box is refused, not checked.
    const eleventh = screen.getByRole('checkbox', { name: 'Company 11' }) as HTMLInputElement
    fireEvent.click(eleventh)

    expect(eleventh.checked).toBe(false)
    expect(screen.getByRole('alert').textContent).toContain(
      `At most ${MAX_COMPETITORS} competitors`
    )
  })

  it('lets the tenth selection through, so the ceiling is ten and not nine', () => {
    renderFilters(Array.from({ length: 9 }, (_, index) => `company-${index + 1}`))

    const tenth = screen.getByRole('checkbox', { name: 'Company 10' }) as HTMLInputElement
    fireEvent.click(tenth)

    expect(tenth.checked).toBe(true)
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('select-all caps at the ceiling, stays checked, and clears on the second activation', () => {
    renderFilters()

    const bulk = () =>
      screen.getByRole('checkbox', { name: 'Select all competitors' }) as HTMLInputElement
    const competitorBoxes = () =>
      screen
        .getAllByRole('checkbox')
        .filter((box) => (box.getAttribute('value') ?? '').startsWith('company-'))
    const checked = () => competitorBoxes().filter((box) => (box as HTMLInputElement).checked)

    fireEvent.click(bulk())

    // Twelve companies means eleven selectable competitors; the shortcut is
    // capped exactly like an individual eleventh click, never truncated in
    // silence -- and the box reflects the CAP it made, or it could never clear.
    expect(checked()).toHaveLength(MAX_COMPETITORS)
    expect(bulk().checked).toBe(true)
    expect(screen.getByRole('alert').textContent).toContain(
      `At most ${MAX_COMPETITORS} competitors`
    )

    fireEvent.click(bulk())
    expect(checked()).toHaveLength(0)
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('select-all selects and clears the whole set below the ceiling', () => {
    renderFilters([], companies.slice(0, 4))

    const bulk = () =>
      screen.getByRole('checkbox', { name: 'Select all competitors' }) as HTMLInputElement
    fireEvent.click(bulk())
    expect(
      screen.getAllByRole('checkbox').filter((box) => (box as HTMLInputElement).checked)
    ).toHaveLength(4) // the bulk box + three competitors
    fireEvent.click(bulk())
    expect(
      screen.getAllByRole('checkbox').filter((box) => (box as HTMLInputElement).checked)
    ).toHaveLength(0)
  })

  it('still allows removing a selection when the ceiling is reached', () => {
    renderFilters(Array.from({ length: MAX_COMPETITORS }, (_, index) => `company-${index + 1}`))

    const first = screen.getByRole('checkbox', { name: 'Company 1' }) as HTMLInputElement
    fireEvent.click(first)

    expect(first.checked).toBe(false)
    expect(screen.queryByRole('alert')).toBeNull()
  })
})

describe('the period picker', () => {
  it('offers only whole-period starts', () => {
    const today = new Date('2026-12-18T10:00:00Z')

    const months = periodStarts('month', today, 3)
    expect(months).toEqual(['2026-12-01', '2026-11-01', '2026-10-01'])

    const quarters = periodStarts('quarter', today, 3)
    expect(quarters).toEqual(['2026-10-01', '2026-07-01', '2026-04-01'])

    const years = periodStarts('year', today, 3)
    expect(years).toEqual(['2026-01-01', '2025-01-01', '2024-01-01'])
  })

  it('navigates with the selected competitors on apply', async () => {
    renderFilters(['company-1'])

    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))

    await waitFor(() => {
      expect(push).toHaveBeenCalledTimes(1)
    })

    const target = String(push.mock.calls.at(0)?.at(0) ?? '')
    expect(target).toContain('competitor_ids=company-1')
    expect(target).toContain('granularity=month')
    expect(target).toContain('period_start=2026-12-01')
  })
})

describe('the category control', () => {
  it('lists the categories it is given and applies the chosen one', async () => {
    // spec 015 T019: the options are the live GET /product-categories list,
    // passed by the page; the chosen id becomes the filter, never the name.
    render(
      <ComparisonFilters
        companies={companies}
        categories={[
          { id: 'cat-1', name: 'Snacks' },
          { id: 'cat-2', name: 'Drinks' }
        ]}
        values={{
          competitorIds: [],
          granularity: 'month',
          periodStart: '2026-12-01',
          regionId: null,
          productCategoryId: null,
          projectId: null
        }}
        labels={{
          ...labels,
          category: 'Category',
          allCategories: 'All categories'
        }}
      />
    )

    const select = screen.getByRole('combobox', { name: /Category/ })
    expect(screen.getByRole('option', { name: 'Snacks' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'Drinks' })).toBeInTheDocument()

    fireEvent.change(select, { target: { value: 'cat-1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))

    await waitFor(() => {
      expect(push).toHaveBeenCalledTimes(1)
    })
    expect(String(push.mock.calls.at(0)?.at(0) ?? '')).toContain('product_category_id=cat-1')
  })
})

describe('the competitor control with no options', () => {
  it('says why it is empty instead of rendering a bare legend', () => {
    // CodeRabbit, 13 Dec: the dashboard passes an empty company list, because
    // no endpoint serves a tenant company directory yet -- the API exposes
    // five operations and none of them lists companies. The control rendered
    // `null` for that case, so the reader got a legend with nothing under it
    // and could not tell "no competitors tracked" from "this failed to load".
    render(
      <ComparisonFilters
        companies={[]}
        values={{
          competitorIds: [],
          granularity: 'month',
          periodStart: '2026-12-01',
          regionId: null,
          productCategoryId: null,
          projectId: null
        }}
        labels={{ ...labels, directoryPending: 'The full list arrives with the directory routes' }}
      />
    )

    expect(screen.getByText('The full list arrives with the directory routes')).toBeInTheDocument()
    // And no phantom options: the legend must not sit above an empty list.
    expect(screen.queryAllByRole('checkbox')).toHaveLength(0)
  })

  it('still lists options when the directory does supply them', () => {
    // The control: the empty state must not swallow a populated list.
    renderFilters()
    expect(
      screen.queryByText('The full list arrives with the directory routes')
    ).not.toBeInTheDocument()
    expect(screen.queryAllByRole('checkbox').length).toBeGreaterThan(0)
  })
})

describe('a period older than the ones on offer', () => {
  function renderOld() {
    render(
      <ComparisonFilters
        companies={companies}
        values={{
          competitorIds: ['company-1'],
          granularity: 'month',
          periodStart: '2020-03-01',
          regionId: null,
          productCategoryId: null,
          projectId: null
        }}
        labels={labels}
      />
    )
    return screen.getByLabelText('Period') as HTMLSelectElement
  }
  const applied = () => {
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    return new URLSearchParams(String(push.mock.calls.at(-1)?.[0]).split('?')[1])
  }

  it('is the one shown, and the one applied', () => {
    const period = renderOld()
    expect(period.value).toBe('2020-03-01')
    expect(applied().get('period_start')).toBe('2020-03-01')
  })

  it('can be left for a newer one, and come back to', () => {
    const period = renderOld()
    const newest = periodStarts('month', new Date())[0]!
    fireEvent.change(period, { target: { value: newest } })
    expect(applied().get('period_start')).toBe(newest)
    expect([...period.options].map((o) => o.value)).toContain('2020-03-01')
  })

  it('is not offered as a year', () => {
    const period = renderOld()
    fireEvent.click(screen.getByRole('radio', { name: 'Year' }))
    expect([...period.options].map((o) => o.value)).toEqual(periodStarts('year', new Date()))
  })
})

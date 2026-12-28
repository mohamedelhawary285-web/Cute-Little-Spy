import type { RegionOut } from '@cute-little-spy/api-client'
import { describe, expect, it } from 'vitest'

import { everyPage } from '../../api/every-page'
import {
  ancestorsOf,
  buildTree,
  coverageChange,
  descendantsOf,
  findRegions,
  MOST_LEVELS
} from '../region-tree'

const region = (id: string, name_en: string, name_ar: string, parent: string | null = null) =>
  ({ id, name_en, name_ar, parent_region_id: parent, country: 'SA' }) as RegionOut

const SAUDI = [
  region('ah', 'Al Ahsa', 'الأحساء', 'ea'),
  region('kh', 'Al Kharj', 'الخرج', 'rr'),
  region('qa', 'Al Qassim', 'القصيم'),
  region('bu', 'Buraydah', 'بريدة', 'qa'),
  region('ea', 'Eastern Province', 'المنطقة الشرقية'),
  region('nr', 'North Riyadh', 'شمال الرياض', 'ry'),
  region('ry', 'Riyadh', 'الرياض', 'rr'),
  region('rr', 'Riyadh Region', 'منطقة الرياض')
]
const ids = (rows: { id: string }[]) => rows.map((row) => row.id)

describe('the order', () => {
  it('puts every region after the one it is in, by the name of the language', () => {
    const rows = buildTree(SAUDI, 'en')
    expect(ids(rows)).toEqual(['qa', 'bu', 'ea', 'ah', 'rr', 'kh', 'ry', 'nr'])
    expect(rows.map((row) => row.level)).toEqual([0, 1, 0, 1, 0, 1, 1, 2])
    expect(rows.filter((row) => row.below).map((row) => row.id)).toEqual(['qa', 'ea', 'rr', 'ry'])
    expect(ids(buildTree(SAUDI, 'ar').filter((row) => row.level === 0))).toEqual(['qa', 'ea', 'rr'])
  })
  it('gives each region its name in both languages', () => {
    expect(buildTree(SAUDI, 'en')[0]).toMatchObject({ name: 'Al Qassim', other: 'القصيم' })
    expect(buildTree(SAUDI, 'ar')[0]).toMatchObject({ name: 'القصيم', other: 'Al Qassim' })
  })
})

describe('the depth', () => {
  it('keeps eight levels', () => {
    const chain = Array.from({ length: MOST_LEVELS }, (_, n) =>
      region(`l${n}`, `Level ${n}`, `المستوى ${n}`, n ? `l${n - 1}` : null)
    )
    const rows = buildTree([...chain].reverse(), 'en')
    expect(MOST_LEVELS).toBe(8)
    expect(rows.map((row) => row.level)).toEqual([0, 1, 2, 3, 4, 5, 6, 7])
    expect(ids(ancestorsOf(rows, 'l7'))).toEqual(['l6', 'l5', 'l4', 'l3', 'l2', 'l1', 'l0'])
  })
})

describe('a tree that does not add up', () => {
  it('shows a region whose parent is missing at the top', () => {
    const rows = buildTree([region('bu', 'Buraydah', 'بريدة', 'gone'), ...SAUDI.slice(2, 3)], 'en')
    expect(rows).toMatchObject([
      { id: 'qa', level: 0 },
      { id: 'bu', level: 0, parentId: null }
    ])
  })
  it('loses no region to a circle, and ends', () => {
    const rows = buildTree([region('a', 'A', 'أ', 'b'), region('b', 'B', 'ب', 'a')], 'en')
    expect(ids(rows).sort()).toEqual(['a', 'b'])
  })
})

describe('pages of results', () => {
  it('are joined, a child before its parent and a repeated row included', async () => {
    const pages: Record<string, { items: RegionOut[]; next_cursor: string | null }> = {
      first: { items: SAUDI.slice(0, 3), next_cursor: 'second' },
      second: { items: SAUDI.slice(2, 6), next_cursor: 'third' },
      third: { items: SAUDI.slice(6), next_cursor: null }
    }
    const all = await everyPage(async ({ cursor }) => pages[cursor ?? 'first']!)
    expect(all).toHaveLength(9)
    expect(buildTree(all, 'en')).toEqual(buildTree(SAUDI, 'en'))
  })
  it('end when the server repeats itself', async () => {
    let asked = 0
    await everyPage(async () => ({ items: [++asked], next_cursor: 'same' }))
    expect(asked).toBe(2)
  })
})

describe('what is above and below', () => {
  const rows = buildTree(SAUDI, 'en')
  it('finds both, at any distance', () => {
    expect(ids(ancestorsOf(rows, 'nr'))).toEqual(['ry', 'rr'])
    expect(ids(descendantsOf(rows, 'rr'))).toEqual(['kh', 'ry', 'nr'])
    expect(descendantsOf(rows, 'nr')).toEqual([])
    expect(ancestorsOf(rows, 'unknown')).toEqual([])
    expect(descendantsOf(rows, 'unknown')).toEqual([])
  })
})

describe('the search', () => {
  const rows = buildTree(SAUDI, 'en')
  it('finds a name in either language, and shows where it is', () => {
    expect(ids(findRegions(rows, ' NORTH '))).toEqual(['rr', 'ry', 'nr'])
    expect(ids(findRegions(rows, 'بريدة'))).toEqual(['qa', 'bu'])
    // Typed without the hamza, as many people do.
    expect(ids(findRegions(rows, 'الاحساء'))).toEqual(['ea', 'ah'])
    expect(findRegions(rows, 'Jeddah')).toEqual([])
    expect(findRegions(rows, '  ')).toBe(rows)
  })
})

describe('who covers a region after a move', () => {
  const rows = buildTree(SAUDI, 'en')
  const change = (id: string, to: string | null) => {
    const { gained, lost } = coverageChange(rows, id, to)
    return [ids(gained), ids(lost)]
  }
  it('names every place whose supervisors gain or lose it, and no other', () => {
    expect(change('kh', 'qa')).toEqual([['qa'], ['rr']])
    expect(change('nr', 'qa')).toEqual([['qa'], ['ry', 'rr']])
    // Riyadh Region covers it before and after.
    expect(change('kh', 'ry')).toEqual([['ry'], []])
    expect(change('nr', 'rr')).toEqual([[], ['ry']])
    expect(change('kh', null)).toEqual([[], ['rr']])
    expect(change('qa', 'ea')).toEqual([['ea'], []])
    expect(change('kh', 'rr')).toEqual([[], []])
  })
})

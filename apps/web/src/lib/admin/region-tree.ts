import type { RegionOut } from '@cute-little-spy/api-client'

/**
 * Regions as a tree (spec 002 T076; FR-035). The API gives a flat list in
 * pages; the pages show it as rows in reading order, each with its level.
 * Everything below a region follows it directly.
 */

/** The database refuses a ninth level (P0007). */
export const MOST_LEVELS = 8

export type RegionRow = {
  id: string
  /** In the language of the page, and in the other one. */
  name: string
  other: string
  nameEn: string
  nameAr: string
  country: string
  parentId: string | null
  /** 0 for a region at the top. */
  level: number
  /** There are regions below it. */
  below: boolean
}

export function buildTree(regions: readonly RegionOut[], locale: string): RegionRow[] {
  // A region added between two pages can move another one into both.
  const known = new Map(regions.map((region) => [region.id, region]))
  const nameOf = (region: RegionOut) => (locale === 'ar' ? region.name_ar : region.name_en)
  const byName = new Intl.Collator(locale, { numeric: true })
  const sorted = [...known.values()].sort(
    (a, b) => byName.compare(nameOf(a), nameOf(b)) || a.id.localeCompare(b.id)
  )
  const children = new Map<string | null, RegionOut[]>()
  for (const region of sorted) {
    const parent = region.parent_region_id
    const key = parent && known.has(parent) ? parent : null
    children.set(key, [...(children.get(key) ?? []), region])
  }

  const rows: RegionRow[] = []
  const placed = new Set<string>()
  const place = (region: RegionOut, parentId: string | null, level: number) => {
    if (placed.has(region.id)) return
    placed.add(region.id)
    const below = children.get(region.id) ?? []
    rows.push({
      id: region.id,
      name: nameOf(region),
      other: locale === 'ar' ? region.name_en : region.name_ar,
      nameEn: region.name_en,
      nameAr: region.name_ar,
      country: region.country,
      parentId,
      level,
      below: below.length > 0
    })
    for (const child of below) place(child, region.id, level + 1)
  }
  for (const region of children.get(null) ?? []) place(region, null, 0)
  // The database allows no circle; a region in one would otherwise be lost.
  for (const region of sorted) place(region, null, 0)
  return rows
}

/** The regions a region is in, the nearest first. */
export function ancestorsOf(rows: readonly RegionRow[], id: string | null): RegionRow[] {
  const above: RegionRow[] = []
  let at = rows.find((row) => row.id === id)?.parentId
  while (at) {
    const row = rows.find((candidate) => candidate.id === at)
    if (!row || above.includes(row)) break
    above.push(row)
    at = row.parentId
  }
  return above
}

/** Everything below a region, in reading order. */
export function descendantsOf(rows: readonly RegionRow[], id: string): RegionRow[] {
  const start = rows.findIndex((row) => row.id === id)
  if (start < 0) return []
  const end = rows.findIndex((row, index) => index > start && row.level <= rows[start]!.level)
  return rows.slice(start + 1, end < 0 ? undefined : end)
}

/** Without case, marks and hamza: people search the way they type. */
const plain = (text: string) => text.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().trim()

/** The regions with this in a name, each with the regions it is in. */
export function findRegions(rows: RegionRow[], search: string): RegionRow[] {
  const wanted = plain(search)
  if (!wanted) return rows
  const kept = new Set<string>()
  for (const row of rows) {
    if (!plain(row.name).includes(wanted) && !plain(row.other).includes(wanted)) continue
    for (const { id } of [row, ...ancestorsOf(rows, row.id)]) kept.add(id)
  }
  return rows.filter((row) => kept.has(row.id))
}

/**
 * The places whose supervisors start or stop covering a region when it moves.
 * A place that holds it before and after is in neither list.
 */
export function coverageChange(
  rows: readonly RegionRow[],
  id: string,
  to: string | null
): { gained: RegionRow[]; lost: RegionRow[] } {
  const before = ancestorsOf(rows, id)
  const after = [...rows.filter((row) => row.id === to), ...ancestorsOf(rows, to)]
  return {
    gained: after.filter((row) => !before.includes(row)),
    lost: before.filter((row) => !after.includes(row))
  }
}

import { ApiError } from '@/lib/api/errors'
import { UUID } from '@/lib/records/types'

/**
 * The words a refused change of a region leads to, and what its form sends
 * (spec 002 T076; FR-035). Nothing here calls the API: see `server.ts` for the
 * list and `region-actions.ts` for the changes.
 */

/** As the API and the database allow (`regions.name_en`). */
export const LONGEST_NAME = 160

export type Problem =
  | 'nameEn'
  | 'nameAr'
  | 'taken'
  | 'depth'
  | 'cycle'
  | 'parentGone'
  | 'inUse'
  | 'gone'
  | 'forbidden'
  | 'signedOut'
  | 'teamChanged'
  | 'failed'
  | 'unknown'
  | 'unknownDelete'

export type Refusal = { problems: Problem[] }
export type Answer = { done: true } | Refusal
export type RegionChange = {
  name_en?: string
  name_ar?: string
  parent_region_id?: string | null
  country?: string
}

export const refused = (...problems: Problem[]): Refusal => ({ problems })

/**
 * What the form sends. Only the fields it has: editing leaves out what was not
 * touched, so that two people changing different things both keep their change.
 */
export function readRegion(form: FormData): { body: RegionChange } | Refusal {
  const text = (name: string) => {
    const value = form.get(name)
    return typeof value === 'string' ? value.trim() : null
  }
  const body: RegionChange = {}
  const problems: Problem[] = []
  for (const [field, problem] of [
    ['name_en', 'nameEn'],
    ['name_ar', 'nameAr']
  ] as const) {
    const name = text(field)
    if (name === null) continue
    if (name) body[field] = name
    else problems.push(problem)
  }
  if (problems.length) return { problems }
  const parent = text('parent_region_id')
  if (parent !== null) {
    if (parent && !UUID.test(parent)) return refused('failed')
    body.parent_region_id = parent || null
  }
  const country = text('country')
  if (country !== null) {
    if (!/^[A-Z]{2}$/.test(country)) return refused('failed')
    body.country = country
  }
  return { body }
}

const PLACE: Record<string, Problem> = {
  cycle: 'cycle',
  depth_exceeded: 'depth',
  cross_tenant_parent: 'parentGone'
}

/** The API's refusal of a change. No answer, or a broken one, is never "it failed". */
export function explainRegion(cause: unknown, deleting = false): Refusal {
  const unknown = refused(deleting ? 'unknownDelete' : 'unknown')
  if (!(cause instanceof ApiError)) return unknown
  switch (cause.slug) {
    case 'region_hierarchy_invalid':
      return refused(PLACE[cause.problem.reason ?? ''] ?? 'failed')
    case 'region_in_use':
      return refused('inUse')
    case 'conflict':
      // Deleting: something started to refer to it just now.
      return refused(deleting ? 'inUse' : 'taken')
    case 'not_found':
      return refused('gone')
    case 'forbidden':
      return refused('forbidden')
    case 'unauthenticated':
      return refused('signedOut')
    default:
      return cause.problem.status >= 500 ? unknown : refused('failed')
  }
}

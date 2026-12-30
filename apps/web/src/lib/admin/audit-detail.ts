import type { AuditEntry } from '@cute-little-spy/api-client'

import { UUID } from '@/lib/records/types'

import { asRole, type Role } from './access'
import { shortCode } from './audit-text'

/**
 * What an entry says about its subject (spec 002 T094). The metadata has no
 * fixed shape, and older entries keep the shape they were written with: a
 * detail that cannot be read in full is left out.
 */

/** Names by id, or null when they did not load. */
export type Names = ReadonlyMap<string, string> | null

/** `gone`: it is no longer there. `code`: nobody can tell, because no names loaded. */
export type Subject =
  { kind: 'named'; name: string } | { kind: 'gone'; code: string } | { kind: 'code'; code: string }

export const RECORD_KINDS = [
  'companies',
  'products',
  'product_details',
  'prices',
  'locations',
  'location_malls',
  'campaigns',
  'promotions',
  'store_images',
  'features',
  'market_share',
  'revenue',
  'reviews',
  'messaging',
  'headcount',
  'fx_rates'
] as const
export type RecordKind = (typeof RECORD_KINDS)[number]

export type AuditDetail =
  | { kind: 'roleChanged'; person: Subject; from: Role; to: Role }
  | { kind: 'personRole'; person: Subject; role: Role }
  | { kind: 'handover' | 'roleEnded'; person: Subject }
  | { kind: 'role'; role: Role }
  | { kind: 'region'; region: Subject }
  | { kind: 'assignment'; person: Subject; region: Subject }
  | { kind: 'record'; record: RecordKind; reason: string | null }
  | { kind: 'switched'; on: boolean }

function subjectOf(id: unknown, names: Names): Subject | null {
  if (typeof id !== 'string' || !UUID.test(id)) return null
  const code = shortCode(id)
  if (!names) return { kind: 'code', code }
  const name = names.get(id)
  if (name === undefined) return { kind: 'gone', code }
  // Still there, but without a name or an address.
  return name ? { kind: 'named', name } : { kind: 'code', code }
}

const textOf = (value: unknown) => (typeof value === 'string' && value.trim() ? value.trim() : null)

const fieldOf = (value: unknown, name: string): unknown =>
  typeof value === 'object' && value !== null ? (value as Record<string, unknown>)[name] : undefined

export function detailOf(
  { action, entity_type, entity_id, metadata }: AuditEntry,
  names: { people: Names; regions: Names }
): AuditDetail | null {
  const get = (name: string) => fieldOf(metadata, name)
  const person = (name: string) => subjectOf(get(name), names.people)

  switch (action) {
    case 'membership.role_changed': {
      const [who, from, to] = [person('user_id'), asRole(get('from_role')), asRole(get('to_role'))]
      return who && from && to ? { kind: 'roleChanged', person: who, from, to } : null
    }
    case 'membership.removed': {
      const [who, role] = [person('user_id'), asRole(get('role'))]
      return who && role ? { kind: 'personRole', person: who, role } : null
    }
    case 'membership.ownership_transferred': {
      const who = person('to_user_id')
      return who ? { kind: 'handover', person: who } : null
    }
    case 'region.deleted': {
      // The entry keeps the name, because the region is gone.
      const name = textOf(get('name_en'))
      const region = name ? { kind: 'named' as const, name } : subjectOf(entity_id, names.regions)
      return region ? { kind: 'region', region } : null
    }
    case 'region.created':
    case 'region.updated': {
      const region = subjectOf(entity_id, names.regions)
      return region ? { kind: 'region', region } : null
    }
    case 'assignment.granted':
    case 'assignment.revoked': {
      const who = person('user_id')
      if (!who) return null
      if (get('reason') === 'role_changed') return { kind: 'roleEnded', person: who }
      const region = subjectOf(get('region_id'), names.regions)
      return region ? { kind: 'assignment', person: who, region } : null
    }
    case 'tenant.auto_approval_changed': {
      const [before, after] = ['before', 'after'].map((name) =>
        fieldOf(get(name), 'auto_approve_enabled')
      )
      // Another of its settings can change while this one stays.
      return typeof before === 'boolean' && typeof after === 'boolean' && before !== after
        ? { kind: 'switched', on: after }
        : null
    }
  }
  if (action.startsWith('invitation.')) {
    const role = asRole(get('role'))
    return role ? { kind: 'role', role } : null
  }
  if (action.startsWith('market_data.') || action.startsWith('review.')) {
    const record = RECORD_KINDS.find((kind) => kind === entity_type)
    return record ? { kind: 'record', record, reason: textOf(get('reason')) } : null
  }
  return null
}

import { safeNextPath } from './next-path'

/**
 * Where a signed-in person goes (spec 002 T015/T026; R12, FR-010, FR-040,
 * FR-046). Pure: the route handler reads `/me`, the remembered cookie and the
 * asked-for page, then this chooses.
 *
 * A tenant is USABLE only while its status is `active`. The remembered tenant
 * is a convenience: it counts only while the person is still a member of it
 * and it is active. A safe `next` is followed for a single usable tenant and
 * once a tenant is chosen; it never opens a suspended tenant.
 */
export type Membership = {
  tenant_id: string
  tenant_name?: string
  tenant_slug?: string
  tenant_status?: string
  role?: string
}

export type Entry = { path: string; tenantId: string | null }

const usable = (memberships: Membership[]) =>
  memberships.filter((m) => (m.tenant_status ?? 'active') === 'active')

const firstPage = (locale: string, role: string | undefined) =>
  role === 'field_supervisor' ? `/${locale}/app/my-area` : `/${locale}/app`

export function chooseEntry(input: {
  memberships: Membership[]
  remembered: string | null
  next: string | null
  locale: string
}): Entry {
  const { memberships, remembered, next, locale } = input
  const active = usable(memberships)
  const fallback = `/${locale}/app`
  // A usable `next` is one safeNextPath kept; anything it refused comes back
  // as the fallback and is ignored, exactly like no `next` at all.
  const sanitized = safeNextPath(next, locale)
  const asked = next && sanitized !== fallback ? sanitized : null

  if (active.length === 0) {
    // Memberships exist but none is usable: every team is suspended.
    return memberships.length
      ? { path: `/${locale}/suspended`, tenantId: null }
      : { path: `/${locale}/no-tenant`, tenantId: null }
  }

  const chosen =
    active.find((m) => m.tenant_id === remembered) ?? (active.length === 1 ? active[0] : undefined)

  if (!chosen) {
    // Several usable teams and none remembered (or the remembered one was
    // left or suspended): the person chooses, and the asked-for page survives.
    return {
      path: asked
        ? `/${locale}/choose-tenant?next=${encodeURIComponent(asked)}`
        : `/${locale}/choose-tenant`,
      tenantId: null
    }
  }

  return { path: asked ?? firstPage(locale, chosen.role), tenantId: chosen.tenant_id }
}

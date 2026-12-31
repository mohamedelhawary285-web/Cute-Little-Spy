'use server'

import { refresh } from 'next/cache'
import { getLocale } from 'next-intl/server'

import { getServerApiContext } from '@/lib/auth/server'

import { chooseEntry } from './enter'
import { getMe } from './me'
import { writeActiveTenant } from './session'

export type SwitchState = {
  /** The page to load, as a whole, so that nothing of the team before stays. */
  path?: string
  problem?: 'gone' | 'suspended' | 'failed'
}

/**
 * Switches to another team of the person (spec 002 T083; R12, FR-040, FR-041).
 *
 * The memberships are read again every time, and only they decide. The cookie
 * is written last: after a refusal the person is still where they were. The
 * answer names the page instead of redirecting, because a redirect here keeps
 * the pages the browser already holds, and those are the other team's.
 */
export async function switchTenant(form: FormData): Promise<SwitchState> {
  const locale = await getLocale()
  if (!(await getServerApiContext())) return { path: `/${locale}/sign-in` }
  const me = await getMe()
  if (!me) return { problem: 'failed' }

  const wanted = form.get('to')
  const team = me.memberships.find((m) => m.tenant_id === wanted)
  const entry = team
    ? chooseEntry({ memberships: [team], remembered: team.tenant_id, next: null, locale })
    : null
  if (!entry?.tenantId) {
    // The list on the page is out of date.
    refresh()
    return { problem: team ? 'suspended' : 'gone' }
  }
  await writeActiveTenant(entry.tenantId)
  return { path: entry.path }
}

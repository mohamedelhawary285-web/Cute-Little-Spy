'use server'

import { headers } from 'next/headers'
import { getLocale } from 'next-intl/server'

import { redirect } from '@/i18n/navigation'
import { createApiClient } from '@/lib/api/client'
import { ApiError } from '@/lib/api/errors'
import { getServerApiContext } from '@/lib/auth/server'

import type { AccountState } from './actions'
import { clearInviteToken, readInviteToken, writeInviteToken } from './session'
import { visitorHeaders } from './visitor'

/**
 * Joining with an invitation (spec 002 T056; R4, R5; FR-023 to FR-031). The
 * secret arrives from the address bar once, lives in the protected `invite`
 * cookie, and is never given back to the page. The API decides everything else.
 */

/** Keeps the secret of the link that was opened, in place of an older one. */
export async function keepInvitation(token: string): Promise<boolean> {
  // An action can be called with anything; this is what a link can hold.
  if (typeof token !== 'string' || !/^[\w-]{1,512}$/.test(token)) return false
  await writeInviteToken(token)
  return true
}

const LONGEST_NAME = 200

export async function acceptInvitation(form: FormData): Promise<AccountState> {
  const token = await readInviteToken()
  if (!token) return { step: 'noLink' }

  // The name is asked for only when the API wants one, so it may not be there.
  const typed = form.get('name')
  const name = typeof typed === 'string' ? typed.trim() : null
  if (name === '') return { step: 'name', problem: 'nameEmpty' }
  const length = name === null ? 0 : [...name].length
  if (length > LONGEST_NAME) return { step: 'name', problem: 'nameLong', length }

  const context = await getServerApiContext()
  const incoming = await headers()
  const client = createApiClient({
    baseUrl: process.env.API_BASE_URL ?? 'http://localhost:8000',
    getAccessToken: async () => (await context?.getAccessToken()) ?? null,
    // The invitation names the team, not the browser.
    getTenantId: () => null,
    getVisitorHeaders: () => visitorHeaders(incoming)
  })

  let tenantId: string | null
  try {
    const answer = await client.call('accept_invitation_invitations_accept_post', {
      body: { token, ...(name ? { full_name: name } : {}) }
    })
    if (answer.outcome === 'password_setup_sent') return { step: 'email' }
    if (answer.outcome === 'sign_in_required') return { step: 'signIn' }
    tenantId = answer.tenant_id ?? null
  } catch (cause) {
    if (!(cause instanceof ApiError)) return { problem: 'unavailable' }
    switch (cause.slug) {
      case 'invitation_invalid':
        // Signed in, it may still work for another address: "Sign out and try again".
        if (!context) await clearInviteToken()
        return { step: 'unusable' }
      case 'name_required':
        return { step: 'name' }
      case 'unauthenticated':
        return { step: 'signIn' }
      case 'rate_limited':
        return {
          problem: 'tooMany',
          retryAt: new Date(Date.now() + (cause.retryAfter ?? 60) * 1000).toISOString()
        }
      default:
        return { problem: 'unavailable' }
    }
  }
  await clearInviteToken()
  redirect({ href: `/enter?tenant=${tenantId ?? ''}`, locale: await getLocale() })
  return { problem: 'unavailable' }
}

'use server'

import { headers } from 'next/headers'
import { getLocale } from 'next-intl/server'

import { redirect } from '@/i18n/navigation'
import { createApiClient } from '@/lib/api/client'
import { ApiError } from '@/lib/api/errors'
import { getServerApiContext } from '@/lib/auth/server'

import type { AccountState } from './actions'
import { passwordProblem } from './password-rule'
import {
  clearInviteToken,
  installSession,
  readInviteToken,
  writeInviteToken,
  type SessionAnswer
} from './session'
import { visitorHeaders } from './visitor'
import { logCaught } from '@/lib/log'

/**
 * Joining with an invitation (spec 002 T056; R4, R5; D80; FR-023 to FR-031). The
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

/** The API as the person named by `context`, or as nobody. */
async function invitationClient(context: Awaited<ReturnType<typeof getServerApiContext>>) {
  const incoming = await headers()
  return createApiClient({
    baseUrl: process.env.API_BASE_URL ?? 'http://localhost:8000',
    getAccessToken: async () => (await context?.getAccessToken()) ?? null,
    // The invitation names the team, not the browser.
    getTenantId: () => null,
    getVisitorHeaders: () => visitorHeaders(incoming)
  })
}

/** What a refusal means for the page. */
async function refusal(cause: unknown, signedIn: boolean): Promise<AccountState> {
  if (!(cause instanceof ApiError)) return { problem: 'unavailable' }
  switch (cause.slug) {
    case 'invitation_invalid':
      // Signed in, it may still work for another address: "Sign out and try again".
      if (!signedIn) await clearInviteToken()
      return { step: 'unusable' }
    case 'name_required':
      return { step: signedIn ? 'name' : 'new' }
    case 'invitation_email_mismatch':
      return { step: 'new', problem: 'emailOther' }
    case 'password_refused':
      return { step: 'new', problem: 'leaked' }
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

/**
 * What a signed-out visitor needs: an account, or the one they have. It is asked
 * as soon as the link is opened, as nobody and without a password, and such a
 * call changes nothing (FR-024).
 */
export async function lookAtInvitation(): Promise<AccountState> {
  const token = await readInviteToken()
  if (!token) return { step: 'noLink' }
  try {
    const client = await invitationClient(null)
    const answer = await client.call('accept_invitation_invitations_accept_post', {
      body: { token }
    })
    return { step: answer.outcome === 'account_required' ? 'new' : 'signIn' }
  } catch (cause) {
    logCaught('invite.look', cause)
    return refusal(cause, false)
  }
}

/** What the person typed, for the API, or the one field that is wrong. */
function readJoin(
  form: FormData,
  signedIn: boolean
): { body: { full_name?: string; email?: string; password?: string } } | { wrong: AccountState } {
  // The name is asked for only when the API wants one, so it may not be there.
  const typed = form.get('name')
  const name = typeof typed === 'string' ? typed.trim() : null
  const step = signedIn ? 'name' : 'new'
  if (name === '') return { wrong: { step, problem: 'nameEmpty' } }
  const length = name === null ? 0 : [...name].length
  if (length > LONGEST_NAME) return { wrong: { step, problem: 'nameLong', length } }
  const named = name ? { full_name: name } : {}

  // Signed out, a new person joins with a password of their own.
  const password = form.get('password')
  if (signedIn || typeof password !== 'string') return { body: named }
  const address = form.get('email')
  const email = typeof address === 'string' ? address.trim() : ''
  if (!email) return { wrong: { step, problem: 'emailEmpty' } }
  const refused = passwordProblem(password)
  if (refused) return { wrong: { step, ...refused } }
  if (form.get('confirm') !== password) return { wrong: { step, problem: 'mismatch' } }
  return { body: { ...named, email, password } }
}

export async function acceptInvitation(form: FormData): Promise<AccountState> {
  const token = await readInviteToken()
  if (!token) return { step: 'noLink' }
  const context = await getServerApiContext()
  const read = readJoin(form, context !== null)
  if ('wrong' in read) return read.wrong

  let tenantId: string | null
  let session: SessionAnswer | null
  try {
    const client = await invitationClient(context)
    const answer = await client.call('accept_invitation_invitations_accept_post', {
      body: { token, ...read.body }
    })
    if (answer.outcome === 'account_required') return { step: 'new' }
    if (answer.outcome === 'sign_in_required') return { step: 'signIn' }
    tenantId = answer.tenant_id ?? null
    session = answer.session ?? null
  } catch (cause) {
    logCaught('invite.join', cause)
    return refusal(cause, context !== null)
  }
  await clearInviteToken()
  const locale = await getLocale()
  // They have joined, so a session that cannot be kept only means signing in.
  if (session && !(await installSession(session))) redirect({ href: '/sign-in', locale })
  redirect({ href: `/enter?tenant=${tenantId ?? ''}`, locale })
  return { problem: 'unavailable' }
}

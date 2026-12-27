'use server'

import { cookies, headers } from 'next/headers'
import { getLocale } from 'next-intl/server'

import { redirect } from '@/i18n/navigation'

import { INVITATION_PATH, isInvitationPath, safeNextPath } from './next-path'
import {
  clearActiveTenant,
  clearInviteToken,
  createWritableSessionClient,
  readInviteToken
} from './session'
import { visitorHeaders } from './visitor'

/**
 * Sign-in, email links, password reset and sign-out (spec 002 T013/T023;
 * R1, R3, R11; FR-006 to FR-011).
 *
 * Sign-in runs on the web server (R1): a Server Action calls
 * `POST /auth/sign-in` on the API (D48 — never Supabase directly), then
 * installs the returned session with `setSession` on the server client, which
 * writes the cookies. A link is confirmed through `POST /auth/confirm` (R3).
 * Every API call carries the verified visitor headers (R2). A refusal is
 * returned as a problem slug for the form to name; a success redirects.
 */

export type AccountState = {
  problem?: string
  retryAt?: string
  /** Minutes until `retryAt`, stamped by the form when the answer arrives. */
  minutes?: string
  length?: number
  sent?: string
  /** What `/invite/accept` shows next (`invite.ts`). */
  step?: 'email' | 'signIn' | 'name' | 'unusable' | 'noLink'
}

type SessionAnswer = {
  access_token: string
  refresh_token?: string
  expires_in?: number
  token_type?: string
  user?: { id: string }
}

const apiBase = () => process.env.API_BASE_URL ?? 'http://localhost:8000'

async function apiPost(path: string, body: Record<string, unknown>): Promise<Response> {
  return fetch(`${apiBase()}${path}`, {
    method: 'POST',
    headers: {
      'content-type': 'application/json',
      ...(await visitorHeaders(await headers()))
    },
    body: JSON.stringify(body)
  })
}

/** When to try again, from the `Retry-After` seconds the API sent. */
function retryAtOf(response: Response): string {
  const seconds = Number(response.headers.get('retry-after'))
  const wait = Number.isFinite(seconds) && seconds > 0 ? seconds : 60
  return new Date(Date.now() + wait * 1000).toISOString()
}

async function clearSessionCookies(): Promise<void> {
  const store = await cookies()
  for (const cookie of store.getAll()) {
    if (cookie.name.startsWith('sb-')) store.delete(cookie.name)
  }
}

/**
 * Installs the API's session on the writable server client (R1). A session
 * that cannot be installed leaves no cookies behind: the caller hears
 * `unavailable`, never "signed in".
 */
async function install(session: SessionAnswer): Promise<boolean> {
  const supabase = await createWritableSessionClient()
  if (!supabase) return false
  const { error } = await supabase.auth.setSession({
    access_token: session.access_token,
    refresh_token: session.refresh_token,
    expires_in: session.expires_in,
    token_type: session.token_type
    // `user` is not part of a session to install; setSession reads it back
    // from the auth server, which is also what can refuse it.
  } as Parameters<typeof supabase.auth.setSession>[0])
  if (error) {
    await clearSessionCookies()
    return false
  }
  return true
}

const text = (form: FormData, name: string) => {
  const value = form.get(name)
  return typeof value === 'string' ? value : ''
}

export async function signIn(form: FormData): Promise<AccountState> {
  const email = text(form, 'email').trim()
  const password = text(form, 'password')
  if (!email) return { problem: 'emailEmpty' }
  if (!password) return { problem: 'passwordEmpty' }

  let response: Response
  try {
    response = await apiPost('/auth/sign-in', { email, password })
  } catch {
    return { problem: 'unavailable' }
  }
  if (response.status === 429) return { problem: 'tooMany', retryAt: retryAtOf(response) }
  if (response.status === 401) return { problem: 'credentials' }
  if (!response.ok) return { problem: 'unavailable' }

  const session = (await response.json()) as SessionAnswer
  if (!(await install(session))) return { problem: 'unavailable' }

  const locale = await getLocale()
  const asked = text(form, 'next')
  // Back to the invitation the person came from (FR-025).
  if (isInvitationPath(asked, locale)) redirect({ href: INVITATION_PATH, locale })
  const fallback = `/${locale}/app`
  const next = safeNextPath(asked || null, locale)
  redirect({
    href: next !== fallback ? `/enter?next=${encodeURIComponent(next)}` : '/enter',
    locale
  })
  return { problem: 'unavailable' }
}

export async function requestLink(form: FormData): Promise<AccountState> {
  const email = text(form, 'email').trim()
  if (!email) return { problem: 'emailEmpty' }
  const path = text(form, 'kind') === 'password' ? '/auth/password-reset' : '/auth/magic-link'

  let response: Response
  try {
    response = await apiPost(path, { email })
  } catch {
    return { problem: 'unavailable' }
  }
  if (response.status === 429) return { problem: 'tooMany', retryAt: retryAtOf(response) }
  if (!response.ok) return { problem: 'unavailable' }
  // The same answer for every address: whether an account exists is never said.
  return { sent: email }
}

export async function confirmLink(form: FormData): Promise<AccountState> {
  const tokenHash = text(form, 'token_hash')
  const type = text(form, 'type') === 'recovery' ? 'recovery' : 'email'
  if (!tokenHash) return { problem: 'link' }

  let response: Response
  try {
    response = await apiPost('/auth/confirm', { token_hash: tokenHash, type })
  } catch {
    return { problem: 'unavailable' }
  }
  if (response.status === 429) return { problem: 'tooMany', retryAt: retryAtOf(response) }
  if (response.status >= 400 && response.status < 500) return { problem: 'link' }
  if (!response.ok) return { problem: 'unavailable' }

  const session = (await response.json()) as SessionAnswer
  if (!(await install(session))) return { problem: 'unavailable' }
  // The browser that opened an invitation goes back to it, signed in.
  const signedIn = (await readInviteToken()) ? INVITATION_PATH : '/enter'
  redirect({
    href: type === 'recovery' ? '/reset-password' : signedIn,
    locale: await getLocale()
  })
  return { problem: 'unavailable' }
}

export async function setPassword(form: FormData): Promise<AccountState> {
  const password = text(form, 'password')
  if (!password) return { problem: 'passwordEmpty' }
  if (password.length < 10) return { problem: 'short', length: password.length }
  if (!/[A-Za-z]/.test(password)) return { problem: 'letter' }
  if (!/[0-9]/.test(password)) return { problem: 'digit' }

  // Nobody signed in (no session cookies): the recovery link is spent. The
  // update below is checked by Supabase itself; this only avoids asking it.
  const store = await cookies()
  if (!store.getAll().some((cookie) => cookie.name.startsWith('sb-'))) {
    return { problem: 'link' }
  }

  const supabase = await createWritableSessionClient()
  if (!supabase) return { problem: 'unavailable' }

  const { data, error } = await supabase.auth.updateUser({ password })
  if (error) {
    if (error.code === 'weak_password') return { problem: 'leaked' }
    // The session behind the link has ended since: only a new link helps.
    if (error.name === 'AuthSessionMissingError' || error.status === 401 || error.status === 403) {
      return { problem: 'link' }
    }
    // Already the password of this account: what the person asked for is true,
    // so go on, and still end the other sessions.
    if (error.code !== 'same_password') return { problem: 'unavailable' }
  }

  // R11: a reset often follows a stolen password, so every other session
  // ends and this one stays. The page promised it, so a failure is not passed
  // over: saving again finds the same password above and only tries this again.
  try {
    const { error: kept } = await supabase.auth.signOut({ scope: 'others' })
    if (kept) return { problem: 'unavailable' }
  } catch {
    return { problem: 'unavailable' }
  }
  // Back to the invitation (FR-026). An account made for one keeps its mark until
  // it joins (migration 0071), so in a browser that never saw the invitation the
  // page there says what to open.
  const invited = data.user?.app_metadata?.created_by === 'invitation'
  const back = invited || (await readInviteToken()) !== null
  redirect({ href: back ? INVITATION_PATH : '/enter', locale: await getLocale() })
  return { problem: 'unavailable' }
}

async function endSession(): Promise<void> {
  const supabase = await createWritableSessionClient()
  if (supabase) {
    try {
      // This session only. The cookies are cleared below whatever Supabase
      // answers: on a shared computer the next person must find nothing.
      await supabase.auth.signOut({ scope: 'local' })
    } catch {
      // Cleared below regardless.
    }
  }
  await clearSessionCookies()
  await clearActiveTenant()
}

export async function signOut(): Promise<void> {
  await endSession()
  await clearInviteToken()
  redirect({ href: '/sign-in', locale: await getLocale() })
}

/** Signs out on the invitation page, which keeps the invitation for the right person. */
export async function signOutToInvitation(): Promise<void> {
  await endSession()
  redirect({ href: INVITATION_PATH, locale: await getLocale() })
}

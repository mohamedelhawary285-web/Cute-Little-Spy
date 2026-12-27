/** Where an invitation is accepted. Sign-in goes back there when asked to. */
export const INVITATION_PATH = '/invite/accept'

export const isInvitationPath = (value: string | null | undefined, locale: string) =>
  value === `/${locale}${INVITATION_PATH}`

/**
 * The address followed after sign-in (spec 002 T009; FR-010, FR-046).
 *
 * A `next` query parameter is an untrusted value: an outside site, a
 * protocol-relative `//host`, a backslash, a percent-encoded form or another
 * locale must never redirect a person out of the product or into Arabic when
 * they signed in in English (or the reverse). Only a plain path inside
 * `/{locale}/app`, with an optional simple query, is followed: the account
 * pages beside it would send a signed-in person in circles.
 */
const SAFE_PATH = /^\/[A-Za-z0-9/_~?=&.-]+$/

export function safeNextPath(
  value: string | null | undefined,
  locale: string
): string {
  const fallback = `/${locale}/app`
  if (!value || typeof value !== 'string') return fallback
  const rest = value.startsWith(fallback) ? value.slice(fallback.length) : null
  if (rest === null || !/^([/?]|$)/.test(rest)) return fallback
  if (!SAFE_PATH.test(value)) return fallback
  if (value.includes('//') || value.includes('..')) return fallback
  const parts = value.split('?')
  if (parts.length > 2) return fallback
  return value
}

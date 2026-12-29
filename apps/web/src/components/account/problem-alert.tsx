'use client'

import { useLocale, useTranslations } from 'next-intl'
import type { ReactNode } from 'react'

import { Icon } from '@/components/ui/icon'
import type { AccountState } from '@/lib/account/actions'
import { cn } from '@/lib/utils'

const PLAIN = [
  'credentials',
  'emailEmpty',
  'emailOther',
  'passwordEmpty',
  'unavailable',
  'long',
  'letter',
  'digit',
  'leaked',
  'mismatch',
  'link'
] as const

/**
 * Stamps the minutes left until `retryAt`, called from a form's answer
 * handler — the moment the refusal arrives, not during render.
 */
export function stamped(state: AccountState): AccountState {
  if (state.problem !== 'tooMany' || !state.retryAt) return state
  const minutes = String(Math.max(1, Math.ceil((Date.parse(state.retryAt) - Date.now()) / 60_000)))
  return { ...state, minutes }
}

/**
 * The words for an account refusal (spec 002 T013/T014). The slug is the
 * contract; the page never sees the API's own text.
 *
 * `tooMany` names the wait in minutes and as a clock time, both from the
 * `retryAt` the action computed. Numbers and the time are passed as plain
 * strings, so they read in Latin digits in both languages.
 */
export function useProblemText(state: AccountState | null): string | null {
  const t = useTranslations('Account.problems')
  const locale = useLocale()
  if (!state?.problem) return null

  if (state.problem === 'tooMany' && state.retryAt) {
    const when = new Date(state.retryAt)
    const minutes = state.minutes ?? '1'
    const time = new Intl.DateTimeFormat(locale, {
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
      numberingSystem: 'latn'
    }).format(when)
    return t('tooMany', { minutes, count: Number(minutes), time })
  }
  if (state.problem === 'short') {
    const length = state.length ?? 10
    return t('short', { length: String(length), count: length })
  }
  if ((PLAIN as readonly string[]).includes(state.problem)) {
    return t(state.problem as (typeof PLAIN)[number])
  }
  return t('unavailable')
}

/** An error is an icon and bold words, never colour alone (T012). */
export function ProblemAlert({
  id,
  text,
  red,
  quiet
}: {
  id?: string
  text: ReactNode
  /** Only for the password rule. */
  red?: boolean
  /** Changes with every key, so a screen reader is not interrupted by it. */
  quiet?: boolean
}) {
  return (
    <p
      role={quiet ? undefined : 'alert'}
      id={id}
      className={cn(
        'flex items-start gap-2 text-start text-account-sm font-semibold',
        red && 'text-field-error'
      )}
    >
      <Icon name="alert" className="mt-0.5 size-5" />
      <span>{text}</span>
    </p>
  )
}

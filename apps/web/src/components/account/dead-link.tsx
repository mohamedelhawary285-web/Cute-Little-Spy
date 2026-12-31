'use client'

import { useTranslations } from 'next-intl'

import { RequestLink } from './request-link'

/** A used or old email link offers a new one of the same kind (spec 002 T025). */
export function DeadLink({ type }: { type: 'email' | 'recovery' }) {
  const t = useTranslations('Account')
  return (
    <RequestLink
      kind={type === 'recovery' ? 'password' : 'signIn'}
      title={t('dead')}
      text={t('deadText')}
      replaces
    />
  )
}

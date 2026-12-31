'use client'

import { useTranslations } from 'next-intl'

import { RequestLink } from './request-link'

/** One field, always the same answer (spec 002 T014; FR-008). */
export function ForgotPasswordForm() {
  const t = useTranslations('Account')
  return <RequestLink kind="password" title={t('setNew')} text={t('forgotText')} />
}

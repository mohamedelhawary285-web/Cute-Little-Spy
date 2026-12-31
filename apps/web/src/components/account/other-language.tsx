'use client'

import { useLocale, useTranslations } from 'next-intl'
import { useSearchParams } from 'next/navigation'
import { Suspense } from 'react'

import { Link, usePathname } from '@/i18n/navigation'

import { ACCOUNT_LINK } from './account-ui'

/**
 * The same page in the other language. The query comes along, so an email link
 * and the page to go back to survive the change; `next` names a language of its
 * own and is changed too, because sign-in follows only its own language's pages.
 */
function OtherLanguageLink() {
  const t = useTranslations('Account')
  const locale = useLocale()
  const other = locale === 'ar' ? 'en' : 'ar'
  const query = Object.fromEntries(useSearchParams())
  if (query.next?.startsWith(`/${locale}/`)) {
    query.next = `/${other}${query.next.slice(locale.length + 1)}`
  }
  return (
    <Link
      href={{ pathname: usePathname(), query }}
      locale={other}
      lang={other}
      prefetch={false}
      className={`${ACCOUNT_LINK} text-account-sm`}
    >
      {t('otherLanguage')}
    </Link>
  )
}

export function OtherLanguage() {
  return (
    <Suspense>
      <OtherLanguageLink />
    </Suspense>
  )
}

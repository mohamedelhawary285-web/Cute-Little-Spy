import { setRequestLocale } from 'next-intl/server'

import { AccountPage } from '@/components/account/account-page'
import { SignInForm } from '@/components/account/sign-in-form'
import { SignInLogo } from '@/components/account/sign-in-logo'
import { safeNextPath } from '@/lib/account/next-path'

/** Password sign-in, or a link instead (spec 002 T024; FR-003). */
export default async function SignInPage({ params, searchParams }: PageProps<'/[locale]/sign-in'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const { next } = await searchParams
  // "You will go back to the page you opened" is said only when it is true.
  const kept = typeof next === 'string' && safeNextPath(next, locale) === next ? next : undefined

  return (
    <AccountPage logo={<SignInLogo />}>
      <SignInForm next={kept} />
    </AccountPage>
  )
}

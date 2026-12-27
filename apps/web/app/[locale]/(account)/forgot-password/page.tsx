import { setRequestLocale } from 'next-intl/server'

import { AccountLogo } from '@/components/account/account-logo'
import { AccountPage } from '@/components/account/account-page'
import { ForgotPasswordForm } from '@/components/account/forgot-password-form'

/** One field, always the same answer (spec 002 T024; FR-008). */
export default async function ForgotPasswordPage({
  params
}: PageProps<'/[locale]/forgot-password'>) {
  const { locale } = await params
  setRequestLocale(locale)

  return (
    <AccountPage logo={<AccountLogo />}>
      <ForgotPasswordForm />
    </AccountPage>
  )
}

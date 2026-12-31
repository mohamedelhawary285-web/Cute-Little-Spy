import { setRequestLocale } from 'next-intl/server'

import { AccountLogo } from '@/components/account/account-logo'
import { AccountPage } from '@/components/account/account-page'
import { ResetPasswordForm } from '@/components/account/reset-password-form'

// Only for a session a recovery link just made: never prerendered.
export const dynamic = 'force-dynamic'

/** A new password, with the rule shown first (spec 002 T025; FR-009). */
export default async function ResetPasswordPage({ params }: PageProps<'/[locale]/reset-password'>) {
  const { locale } = await params
  setRequestLocale(locale)

  return (
    <AccountPage logo={<AccountLogo look={[-0.8, -0.9]} />}>
      <ResetPasswordForm />
    </AccountPage>
  )
}

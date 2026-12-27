import { setRequestLocale } from 'next-intl/server'

import { AccountLogo } from '@/components/account/account-logo'
import { AccountPage } from '@/components/account/account-page'
import { ConfirmLink } from '@/components/account/confirm-link'

/**
 * Where an email link lands (spec 002 T025; R3). Opening the page uses
 * nothing up, because a scanner must not spend the link; only the button
 * confirms it, through `POST /auth/confirm`.
 */
export default async function ConfirmPage({
  params,
  searchParams
}: PageProps<'/[locale]/auth/confirm'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const { token_hash: tokenHash, type } = await searchParams

  return (
    <AccountPage logo={<AccountLogo look={[0, 0.9]} />}>
      <ConfirmLink
        tokenHash={typeof tokenHash === 'string' ? tokenHash : ''}
        type={type === 'recovery' ? 'recovery' : 'email'}
      />
    </AccountPage>
  )
}

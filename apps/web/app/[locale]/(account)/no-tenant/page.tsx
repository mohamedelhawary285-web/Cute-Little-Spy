import { getTranslations, setRequestLocale } from 'next-intl/server'

import { AccountLogo } from '@/components/account/account-logo'
import { AccountPage } from '@/components/account/account-page'
import { accountButton, AccountIntro, SmallText } from '@/components/account/account-ui'
import { SignOutForm } from '@/components/account/sign-out-form'
import { redirect } from '@/i18n/navigation'
import { getMyEmail, getSignedInAs } from '@/lib/account/me'
import { getServerApiContext } from '@/lib/auth/server'

// Per-person data: never a prerendered copy of somebody else's answer.
export const dynamic = 'force-dynamic'

/** In no team yet: what to do, and the way out (spec 002 T027; audit C11). */
export default async function NoTenantPage({ params }: PageProps<'/[locale]/no-tenant'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const t = await getTranslations('Account')
  if (!(await getServerApiContext())) redirect({ href: '/enter', locale })
  // An address that could not be read is not a reason to leave: `/enter` would
  // send the person straight back here, without end.
  const email = await getMyEmail()
  const person = await getSignedInAs()

  return (
    <AccountPage logo={<AccountLogo look={[-1, 0.2]} />}>
      <AccountIntro title={t('noTenantTitle')}>
        <p>
          {email
            ? t.rich('noTenantText', { address: () => <bdi dir="ltr">{email}</bdi> })
            : t('noTenantTextNoAddress')}
        </p>
      </AccountIntro>
      <div className="flex flex-col gap-2">
        {/* A plain anchor: `/enter` is a route, and must run again each time. */}
        <a href={`/${locale}/enter`} className={accountButton('primary')}>
          {t('checkAgain')}
        </a>
        <SignOutForm />
      </div>
      {person ? (
        <SmallText>{t.rich('signedInAs', { person: () => <bdi>{person}</bdi> })}</SmallText>
      ) : null}
    </AccountPage>
  )
}

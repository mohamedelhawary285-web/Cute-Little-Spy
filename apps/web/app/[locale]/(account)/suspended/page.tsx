import { getTranslations, setRequestLocale } from 'next-intl/server'

import { AccountLogo } from '@/components/account/account-logo'
import { AccountPage } from '@/components/account/account-page'
import { AccountIntro, SmallText } from '@/components/account/account-ui'
import { SignOutForm } from '@/components/account/sign-out-form'
import { redirect } from '@/i18n/navigation'
import { getMe, getSignedInAs } from '@/lib/account/me'

// Per-person data: never a prerendered copy of somebody else's answer.
export const dynamic = 'force-dynamic'

/**
 * A suspended team (spec 002 T027): says so and shows nothing else, no
 * navigation and no tenant data (FR-046). It is the one pressed on the choice
 * page, or the person's only kind of team.
 */
export default async function SuspendedPage({
  params,
  searchParams
}: PageProps<'/[locale]/suspended'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const t = await getTranslations('Account')
  const { tenant } = await searchParams
  const suspended = ((await getMe())?.memberships ?? []).filter(
    (m) => m.tenant_status === 'suspended'
  )
  const team = suspended.find((m) => m.tenant_id === tenant) ?? suspended[0]
  if (!team) {
    redirect({ href: '/enter', locale })
    return null
  }
  const person = await getSignedInAs()

  return (
    <AccountPage logo={<AccountLogo look={[0, 1]} />}>
      <AccountIntro
        title={t.rich('suspendedTitle', {
          team: () => <bdi>{team.tenant_name ?? team.tenant_slug}</bdi>
        })}
      >
        <p>{t('suspendedText')}</p>
      </AccountIntro>
      <SignOutForm look="button" />
      <SmallText>{t.rich('signedInAs', { person: () => <bdi>{person}</bdi> })}</SmallText>
    </AccountPage>
  )
}

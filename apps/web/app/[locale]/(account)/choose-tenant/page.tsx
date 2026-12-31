import { getTranslations, setRequestLocale } from 'next-intl/server'

import { AccountLogo } from '@/components/account/account-logo'
import { AccountPage } from '@/components/account/account-page'
import { AccountIntro } from '@/components/account/account-ui'
import { SignOutForm } from '@/components/account/sign-out-form'
import { Icon } from '@/components/ui/icon'
import { redirect } from '@/i18n/navigation'
import type { Membership } from '@/lib/account/enter'
import { getMe } from '@/lib/account/me'

// Per-person data: never a prerendered copy of somebody else's answer.
export const dynamic = 'force-dynamic'

const ROLES = ['owner', 'admin', 'analyst', 'viewer', 'field_supervisor'] as const

/**
 * Several usable teams, none remembered (spec 002 T027; R12). Choosing goes
 * through `/enter`, which sets the cookie and opens that team's first page; the
 * asked-for page survives the choice. A suspended team is shown and says so.
 */
export default async function ChooseTenantPage({
  params,
  searchParams
}: PageProps<'/[locale]/choose-tenant'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const t = await getTranslations('Account')
  const { next } = await searchParams
  const back = typeof next === 'string' && next ? { next } : undefined

  const teams = (await getMe())?.memberships ?? []
  const usable = (team: Membership) => (team.tenant_status ?? 'active') === 'active'
  if (teams.filter(usable).length < 2) {
    redirect({ href: { pathname: '/enter', query: back }, locale })
  }
  const hrefOf = (team: Membership) =>
    usable(team)
      ? `/${locale}/enter?${new URLSearchParams({ tenant: team.tenant_id, ...back })}`
      : `/${locale}/suspended?${new URLSearchParams({ tenant: team.tenant_id })}`

  return (
    <AccountPage logo={<AccountLogo />}>
      <AccountIntro title={t('chooseTitle')}>
        <p>{t('chooseText')}</p>
      </AccountIntro>
      <ul className="overflow-hidden rounded-account-group bg-muted text-start">
        {teams.map((team) => {
          const role = ROLES.find((name) => name === team.role)
          return (
            <li key={team.tenant_id} className="group">
              <a
                href={hrefOf(team)}
                className="flex min-h-16 items-center justify-between gap-3 ps-4 focus-visible:outline-3 focus-visible:-outline-offset-3 focus-visible:outline-foreground"
              >
                <span className="flex flex-1 items-center justify-between gap-3 self-stretch border-t border-background py-2 pe-4 group-first:border-t-0">
                  <span className="flex min-w-0 flex-col">
                    <bdi className="font-semibold break-words">
                      {team.tenant_name ?? team.tenant_slug ?? team.tenant_id}
                    </bdi>
                    {role ? (
                      <span className="text-account-sm text-muted-foreground">
                        {t(`roles.${role}`)}
                      </span>
                    ) : null}
                  </span>
                  <span className="flex items-center gap-2 text-account-sm text-muted-foreground">
                    {usable(team) ? null : t('suspended')}
                    <Icon name="next" className="rtl:-scale-x-100" />
                  </span>
                </span>
              </a>
            </li>
          )
        })}
      </ul>
      <SignOutForm />
    </AccountPage>
  )
}

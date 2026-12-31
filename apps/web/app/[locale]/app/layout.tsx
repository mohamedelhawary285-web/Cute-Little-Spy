import { setRequestLocale } from 'next-intl/server'

import { AppGuard, BackReload } from '@/components/account/app-guard'
import { Logo } from '@/components/brand/logo'
import { FormTeamProvider } from '@/components/records/form-team'
import { AppNav } from '@/components/shell/app-nav'
import { OtherTab } from '@/components/shell/other-tab'
import { signOut } from '@/lib/account/actions'
import { switchTenant } from '@/lib/account/tenant'
import { adminPagesFor } from '@/lib/admin/access'
import { getServerApiContext } from '@/lib/auth/server'
import { getAccess, getApi, getCompanies } from '@/lib/records/server'

/** Tells an older page from a newer one, in another tab. */
const drawnAt = () => Date.now()

/**
 * Every signed-in page: the navigation, then the page (spec 002 T031).
 * Signed-out visitors go to sign-in with a safe `next`; signed-in visitors
 * without a usable tenant go to `/enter`. A page restored by Back reloads
 * (see `BackReload`), so nothing signed-in survives a sign-out.
 */
export default async function AppLayout({ children, params }: LayoutProps<'/[locale]/app'>) {
  const { locale } = await params
  setRequestLocale(locale)

  if (!(await getServerApiContext())) {
    return <AppGuard locale={locale} to="sign-in" />
  }

  // Before the team is read: a switch after this moment is always newer.
  const at = drawnAt()
  const [companies, access, api] = await Promise.all([getCompanies(), getAccess(), getApi()])

  if (access.usableTenant === false) {
    return <AppGuard locale={locale} to="enter" />
  }

  const teams = { all: access.teams, current: api?.tenantId ?? null }

  return (
    <div className="min-h-dvh lg:flex lg:items-stretch">
      <BackReload />
      <AppNav
        companies={companies}
        canAnalyse={access.canAnalyse}
        isFieldSupervisor={access.isFieldSupervisor}
        person={access.name}
        teams={{ ...teams, switchTo: switchTenant }}
        adminPages={adminPagesFor(access.role)}
        signOut={signOut}
        logo={{
          phone: <Logo name={null} className="h-10 w-28" />,
          rail: <Logo name={null} />
        }}
      />
      <div className="min-w-0 flex-1">
        <OtherTab {...teams} at={at} />
        <FormTeamProvider id={api?.tenantId ?? null}>{children}</FormTeamProvider>
      </div>
    </div>
  )
}

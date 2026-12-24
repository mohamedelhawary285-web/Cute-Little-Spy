import { setRequestLocale } from 'next-intl/server'

import { Logo } from '@/components/brand/logo'
import { AppNav } from '@/components/shell/app-nav'
import { getAccess, getCompanies } from '@/lib/records/server'

/** Every signed-in page: the navigation, then the page. */
export default async function AppLayout({ children, params }: LayoutProps<'/[locale]/app'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const [companies, access] = await Promise.all([getCompanies(), getAccess()])

  return (
    <div className="min-h-dvh lg:flex lg:items-stretch">
      <AppNav
        companies={companies}
        canAnalyse={access.canAnalyse}
        logo={{
          phone: <Logo name={null} className="h-10 w-28" />,
          rail: <Logo name={null} />
        }}
      />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  )
}

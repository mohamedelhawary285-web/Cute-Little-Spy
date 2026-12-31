import { notFound } from 'next/navigation'
import { setRequestLocale } from 'next-intl/server'

import { CompanyHeader } from '@/components/records/company-header'
import { getAccess, getApi, getCompanies, getCompany } from '@/lib/records/server'
import { UUID } from '@/lib/records/types'
import { logCaught } from '@/lib/log'

/** The pages of one company share its header. */
export default async function CompanyLayout({
  children,
  params
}: LayoutProps<'/[locale]/app/competitors/[id]'>) {
  const { locale, id } = await params
  setRequestLocale(locale)
  if (!UUID.test(id)) notFound()

  // Signed out or unreachable: the page itself says so.
  if (!(await getApi())) return children
  let company
  try {
    company = await getCompany(id)
  } catch (cause) {
    logCaught('company', cause)
    return children
  }
  if (!company) notFound()

  const [companies, access] = await Promise.all([getCompanies(), getAccess()])
  return (
    <>
      <CompanyHeader company={company} companies={companies} canAnalyse={access.canAnalyse} />
      {children}
    </>
  )
}

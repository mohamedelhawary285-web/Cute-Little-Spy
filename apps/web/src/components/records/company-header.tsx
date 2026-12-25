'use client'

import { useTranslations } from 'next-intl'

import { currentFor } from '@/components/shell/app-nav'
import { Icon } from '@/components/ui/icon'
import { Link, usePathname } from '@/i18n/navigation'
import { companyHref, tabsFor, type Company } from '@/lib/records/types'
import { cn } from '@/lib/utils'

/**
 * The company's name with a switch to another one, and its pages as tabs
 * (T100). Shown where the side rail, which has both, does not fit.
 */
export function CompanyHeader({
  company,
  companies,
  canAnalyse
}: {
  company: Company
  companies: Company[]
  canAnalyse: boolean
}) {
  const t = useTranslations('Shell')
  const path = usePathname()
  const others = companies.filter((c) => c.id !== company.id)

  return (
    <div className="flex flex-col gap-3 px-4 pt-5 lg:hidden">
      {others.length ? (
        <details key={path} className="relative">
          <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 text-lg font-semibold">
            <bdi>{company.name}</bdi>
            <Icon name="open" />
            <span className="sr-only">{t('switchCompany')}</span>
          </summary>
          <ul className="absolute z-10 rounded-md border border-input bg-card py-2">
            {others.map((c) => (
              <li key={c.id}>
                <Link href={companyHref(c.id)} className="flex min-h-11 items-center px-4 text-sm">
                  <bdi>{c.name}</bdi>
                </Link>
              </li>
            ))}
          </ul>
        </details>
      ) : (
        <p className="text-lg font-semibold">
          <bdi>{company.name}</bdi>
        </p>
      )}
      <nav aria-label={company.name}>
        <ul className="flex flex-wrap gap-2">
          {tabsFor(canAnalyse).map((tab) => {
            const current = currentFor(path, companyHref(company.id, tab))
            return (
              <li key={tab}>
                <Link
                  href={companyHref(company.id, tab)}
                  aria-current={current}
                  className={cn(
                    'inline-flex min-h-11 items-center rounded-full border border-input px-4 text-sm',
                    current && 'border-foreground bg-foreground font-semibold text-background'
                  )}
                >
                  {t(`tabs.${tab}`)}
                </Link>
              </li>
            )
          })}
        </ul>
      </nav>
    </div>
  )
}

import type { MarketSummary } from '@cute-little-spy/api-client'
import { useLocale, useTranslations } from 'next-intl'

import { Link } from '@/i18n/navigation'
import { changeOf, formatDay, formatMonth, scaleFor } from '@/lib/records/format'
import { companyHref } from '@/lib/records/types'

import { ChangeLine, PriceChange } from './price-text'

const COLUMNS = ['name', 'products', 'change', 'branches', 'campaigns'] as const
const CELL = 'py-3.5 pe-4 align-middle'
const TOTAL = 'py-3.5 pe-4 align-top'
const FIGURE =
  'inline-flex min-h-11 min-w-11 items-center text-base font-semibold underline underline-offset-4'

export const priceChangesHref = (month: string) =>
  `/app/competitors/price-changes?month=${month}` as const

/**
 * The competitors with what each has (US14). Every number opens the page that
 * lists its records. The last row holds the figures of all of them.
 */
export function CompanyTable({
  market,
  rows = market.companies
}: {
  market: MarketSummary
  /** Those a search found; the totals are left out then. */
  rows?: MarketSummary['companies']
}) {
  const t = useTranslations('Dashboard.table')
  const locale = useLocale()
  const scale = scaleFor(rows.map((c) => c.latest_price_change?.change_pct ?? null))
  const month = formatMonth(locale, Date.parse(`${market.month}T00:00:00Z`))
  const products = market.companies.reduce((n, c) => n + c.products, 0)
  const { price_changes: moved, competitor_branches: places, running_campaigns: runs } = market
  const whole = rows.length === market.companies.length

  const changes = moved.records ? (
    <Link
      href={priceChangesHref(market.month)}
      className="-my-3 inline-flex min-h-11 items-center underline underline-offset-4"
    >
      {t('changes', { count: moved.records, month, up: moved.up, down: moved.down })}
    </Link>
  ) : (
    t('noChanges', { month })
  )
  const figure = (value: number, href: string, label: string) =>
    value ? (
      <Link href={href} aria-label={label} className={FIGURE}>
        {value}
      </Link>
    ) : (
      <span>{t('none')}</span>
    )

  return (
    <>
      <table aria-label={t('label')} className="hidden w-full text-sm lg:table">
        <thead>
          <tr className="border-b-2 border-input">
            {COLUMNS.map((column) => (
              <th
                key={column}
                scope="col"
                className="pe-4 pb-2.5 text-start font-normal text-muted-foreground"
              >
                {t(`columns.${column}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((c) => {
            const latest = c.latest_price_change
            return (
              <tr key={c.id} className="border-t border-border">
                <th scope="row" className={`${CELL} text-start text-base font-semibold`}>
                  <Link
                    href={companyHref(c.id)}
                    className="inline-flex min-h-11 items-center underline-offset-4 hover:underline"
                  >
                    <bdi className="min-w-0 break-words">{c.name}</bdi>
                  </Link>
                </th>
                <td className={CELL}>
                  {figure(
                    c.products,
                    companyHref(c.id),
                    t('productsOf', { count: c.products, company: c.name })
                  )}
                </td>
                <td className={`${CELL} w-1/3`}>
                  {latest ? (
                    <>
                      <ChangeLine change={changeOf(latest)} scale={scale} isOwn={false} />
                      <PriceChange price={{ ...latest, previous: null }} />
                      <span className="block text-xs text-muted-foreground">
                        {t.rich('changed', {
                          product: latest.product,
                          day: formatDay(locale, latest.on),
                          link: (name) => (
                            <Link
                              href={`${companyHref(c.id)}/${latest.product_id}`}
                              className="underline-offset-4 hover:underline"
                            >
                              <bdi>{name}</bdi>
                            </Link>
                          )
                        })}
                      </span>
                    </>
                  ) : (
                    t('neverChanged')
                  )}
                </td>
                <td className={CELL}>
                  {figure(
                    c.branches,
                    companyHref(c.id, 'branches'),
                    t('branchesOf', { count: c.branches, company: c.name })
                  )}
                </td>
                <td className={CELL}>
                  {figure(
                    c.running_campaigns,
                    `${companyHref(c.id, 'campaigns')}?status=running&period=all`,
                    t('campaignsOf', { count: c.running_campaigns, company: c.name })
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
        {whole ? (
          <tfoot>
            <tr className="border-t-2 border-input">
              <th scope="row" className={`${TOTAL} text-start font-semibold`}>
                {t('all', { count: rows.length })}
              </th>
              <td className={`${TOTAL} font-semibold`}>{products}</td>
              <td className={`${TOTAL} font-semibold`}>{changes}</td>
              <td className={TOTAL}>
                <span className="block font-semibold">{places.records}</span>
                {places.unplaced ? (
                  <span className="block text-xs">{t('unplaced', { count: places.unplaced })}</span>
                ) : null}
                <span className="block text-xs text-muted-foreground">
                  {t('own', { count: places.own })}
                </span>
              </td>
              <td className={TOTAL}>
                <span className="block font-semibold">{runs.records}</span>
                {runs.upcoming ? (
                  <span className="block text-xs">{t('upcoming', { count: runs.upcoming })}</span>
                ) : null}
              </td>
            </tr>
          </tfoot>
        ) : null}
      </table>

      {/* A phone has room for the counts in words, not for five columns. */}
      <div className="lg:hidden">
        {whole ? (
          <p className="text-sm">
            {t('totals', { branches: places.records, campaigns: runs.records })} {changes}
          </p>
        ) : null}
        <ul aria-label={t('label')}>
          {rows.map((c) => (
            <li key={c.id} className="border-t border-border py-3">
              <Link
                href={companyHref(c.id)}
                className="inline-flex min-h-11 items-center text-base font-semibold underline underline-offset-4"
              >
                <bdi className="min-w-0 break-words">{c.name}</bdi>
              </Link>
              <p className="text-sm">
                {t('has', {
                  products: c.products,
                  branches: c.branches,
                  campaigns: c.running_campaigns
                })}
              </p>
            </li>
          ))}
        </ul>
      </div>
    </>
  )
}

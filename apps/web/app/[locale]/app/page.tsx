import type { MarketSummary } from '@cute-little-spy/api-client'
import type { Metadata } from 'next'
import { getTranslations, setRequestLocale } from 'next-intl/server'

import { CompanyTable } from '@/components/records/company-table'
import { CompetitorForm } from '@/components/records/competitor-form'
import { LatestChanges } from '@/components/records/latest-changes'
import { LoadFailed, PageMessage } from '@/components/records/page-message'
import { PriceStanding } from '@/components/records/price-standing'
import { WorkList } from '@/components/records/work-list'
import { buttonClass } from '@/components/ui/button'
import { Link } from '@/i18n/navigation'
import { periodStarts } from '@/lib/analysis/periods'
import { ApiError } from '@/lib/api/errors'
import { formatMoment, formatMonth, todayIn } from '@/lib/records/format'
import { MOST_COMPARED, priceIndexOf, readMonth, type PriceIndex } from '@/lib/records/market'
import {
  getAccess,
  getApi,
  getCompanies,
  getComparison,
  getMarket,
  getTenant
} from '@/lib/records/server'
import { companyHref } from '@/lib/records/types'

const MAIN = 'flex flex-col gap-10 px-4 py-8 lg:gap-12 lg:px-12 lg:py-10'
const HEADLINE = 'max-w-140 text-xl leading-tight font-light text-balance lg:text-2xl'

export async function generateMetadata({ params }: PageProps<'/[locale]/app'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Dashboard' })
  return { title: t('title') }
}

/** Where we stand, what competitors did, and what waits for the reader (US14). */
export default async function DashboardPage({ params, searchParams }: PageProps<'/[locale]/app'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const t = await getTranslations({ locale, namespace: 'Dashboard' })
  const page = await getTranslations({ locale, namespace: 'Records.page' })
  const { period_start: asked } = await searchParams

  if (!(await getApi())) {
    return (
      <main className={MAIN}>
        <PageMessage level={1} title={page('signedOut')} text={page('signedOutText')} />
      </main>
    )
  }

  const [tenant, companies, access] = await Promise.all([getTenant(), getCompanies(), getAccess()])
  const today = todayIn(tenant.timezone)
  const month = readMonth(asked, today)
  const rivals = companies.filter((c) => !c.isOwn)
  const compared = rivals.slice(0, MOST_COMPARED)

  let market: MarketSummary
  let index: PriceIndex | null = null
  try {
    const [found, comparison] = await Promise.all([
      getMarket(month),
      compared.length
        ? getComparison(
            month,
            compared.map((c) => c.id)
          )
        : null
    ])
    market = found
    if (!found.companies.length) index = { state: 'missing', what: 'competitors' }
    else if (comparison) index = priceIndexOf(comparison, companies)
  } catch (cause) {
    const forbidden = cause instanceof ApiError && cause.problem.status === 403
    return (
      <main className={MAIN}>
        <LoadFailed forbidden={forbidden} again={`/${locale}/app`} />
      </main>
    )
  }

  const monthName = (day: string) => formatMonth(locale, Date.parse(`${day}T00:00:00Z`))
  const months = periodStarts('month', new Date(`${today}T00:00:00Z`))
  if (!months.includes(month)) months.push(month)
  const moment = (at: string) => formatMoment(locale, at, tenant.timezone)
  const own = companies.find((c) => c.isOwn)

  return (
    <main className={MAIN}>
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div>
          {index?.state === 'ready' ? (
            <>
              <h1 className={HEADLINE}>
                {index.ours
                  ? t(index.ours > 0 ? 'above' : 'below', { pct: Math.abs(index.ours) })
                  : t('equal')}
              </h1>
              <p className="mt-2 text-sm text-muted-foreground">
                {index.at ? t('from', { count: index.records, time: moment(index.at) }) : null}
              </p>
              {index.late ? <p className="text-sm">{t(index.late)}</p> : null}
              {index.skipped ? (
                <p className="text-sm">{t('leftOut', { count: index.skipped })}</p>
              ) : null}
              {rivals.length > compared.length ? (
                <p className="text-sm">
                  {t.rich('firstOnly', {
                    count: compared.length,
                    link: (c) => (
                      <Link href="/app/comparison" className="underline underline-offset-4">
                        {c}
                      </Link>
                    )
                  })}
                </p>
              ) : null}
            </>
          ) : index?.state === 'missing' ? (
            <>
              <h1 className={HEADLINE}>
                {t(`missing.${index.what}.title`, { month: monthName(month) })}
              </h1>
              <p className="mt-2 max-w-140">{t(`missing.${index.what}.text`)}</p>
              {index.what === 'ours' && own ? (
                <Link href={companyHref(own.id)} className={`${buttonClass('outline')} mt-4`}>
                  {t('ourPrices')}
                </Link>
              ) : null}
              {index.what === 'competitors' && access.canEdit ? (
                <div className="mt-4">
                  <CompetitorForm country={tenant.country} />
                </div>
              ) : null}
            </>
          ) : (
            <>
              <h1 className={HEADLINE}>{t(index ? 'computing' : 'notLoaded')}</h1>
              <p className="mt-2 max-w-140">{t(index ? 'computingText' : 'notLoadedText')}</p>
              {/* A plain link on purpose: it asks the server for the whole page again. */}
              <a
                href={`/${locale}/app?period_start=${month}`}
                className={`${buttonClass('outline')} mt-4`}
              >
                {page('again')}
              </a>
            </>
          )}
        </div>
        <form action={`/${locale}/app`} className="flex flex-wrap items-end gap-3 text-sm">
          <label className="flex flex-col gap-1 text-muted-foreground">
            {t('period')}
            <select
              name="period_start"
              defaultValue={month}
              className="min-h-11 w-44 rounded-md border border-input bg-card px-3 text-base text-foreground"
            >
              {months.map((m) => (
                <option key={m} value={m}>
                  {monthName(m)}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" className={buttonClass('outline')}>
            {t('show')}
          </button>
        </form>
      </div>

      {index?.state === 'ready' ? <PriceStanding standings={index.standings} /> : null}

      {market.companies.length ? (
        <section aria-labelledby="competitors">
          <h2 id="competitors" className="text-lg font-semibold">
            {t('competitors')}
          </h2>
          <p className="mb-4 text-sm text-muted-foreground">
            {t('asOf', { time: moment(market.as_of) })}
          </p>
          <CompanyTable market={market} />
        </section>
      ) : null}

      <div className="grid gap-10 lg:grid-cols-2 lg:gap-16">
        <section aria-labelledby="changed">
          <h2 id="changed" className="mb-4 text-lg font-semibold">
            {t('changed')}
          </h2>
          <LatestChanges news={market.latest_changes} />
        </section>
        {market.work ? (
          <section aria-labelledby="work">
            <h2 id="work" className="text-lg font-semibold">
              {t('needsWork')}
            </h2>
            <p className="mb-4 text-sm text-muted-foreground">{t('needsWorkWho')}</p>
            <WorkList work={market.work} />
          </section>
        ) : null}
      </div>
    </main>
  )
}

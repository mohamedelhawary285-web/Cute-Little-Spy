import type { MarketSummary } from '@cute-little-spy/api-client'
import type { Metadata } from 'next'
import { getTranslations, setRequestLocale } from 'next-intl/server'

import { CompanyTable } from '@/components/records/company-table'
import { CompetitorForm } from '@/components/records/competitor-form'
import { LoadFailed, PageMessage } from '@/components/records/page-message'
import { StateTag } from '@/components/records/price-text'
import { buttonClass } from '@/components/ui/button'
import { Link } from '@/i18n/navigation'
import { ApiError } from '@/lib/api/errors'
import { todayIn } from '@/lib/records/format'
import { readMonth } from '@/lib/records/market'
import { getAccess, getApi, getMarket, getTenant, getWaitingCompanies } from '@/lib/records/server'
import { logCaught } from '@/lib/log'

const MAIN = 'flex flex-col gap-8 px-4 py-8 lg:gap-10 lg:px-12 lg:py-10'

export async function generateMetadata({
  params
}: PageProps<'/[locale]/app/competitors'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Records.competitors' })
  return { title: t('title') }
}

/** Everyone we follow, with what each has now (US14). */
export default async function CompetitorsPage({
  params,
  searchParams
}: PageProps<'/[locale]/app/competitors'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const t = await getTranslations({ locale, namespace: 'Records' })
  const search = await searchParams
  const q = typeof search.q === 'string' ? search.q.trim().slice(0, 200) : ''

  if (!(await getApi())) {
    return (
      <main className={MAIN}>
        <PageMessage level={1} title={t('page.signedOut')} text={t('page.signedOutText')} />
      </main>
    )
  }

  const [tenant, access] = await Promise.all([getTenant(), getAccess()])
  let market: MarketSummary
  let waiting: Awaited<ReturnType<typeof getWaitingCompanies>> = []
  try {
    ;[market, waiting] = await Promise.all([
      getMarket(readMonth(undefined, todayIn(tenant.timezone))),
      access.canEdit ? getWaitingCompanies() : []
    ])
  } catch (cause) {
    logCaught('competitors', cause)
    const forbidden = cause instanceof ApiError && cause.problem.status === 403
    return (
      <main className={MAIN}>
        <LoadFailed forbidden={forbidden} again={`/${locale}/app/competitors`} />
      </main>
    )
  }

  const all = market.companies
  const found = all.filter((c) =>
    c.name.toLocaleLowerCase(locale).includes(q.toLocaleLowerCase(locale))
  )
  const add = access.canEdit ? <CompetitorForm country={tenant.country} /> : null

  return (
    <main className={MAIN}>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">{t('competitors.title')}</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            {t('competitors.count', { count: all.length })}
          </p>
        </div>
        {add}
      </div>

      {all.length ? (
        <>
          <form
            action={`/${locale}/app/competitors`}
            role="search"
            className="flex flex-wrap items-end gap-4 text-sm"
          >
            <label className="flex w-full flex-col gap-1 sm:w-90">
              {t('competitors.find')}
              <input
                type="search"
                name="q"
                dir="auto"
                defaultValue={q}
                className="min-h-11 w-full rounded-md border border-input bg-card px-3 text-base"
              />
            </label>
            <button type="submit" className={buttonClass('outline')}>
              {t('list.show')}
            </button>
          </form>
          {found.length ? (
            <CompanyTable market={market} rows={found} />
          ) : (
            <PageMessage title={t('competitors.noMatch')} text={t('competitors.noMatchText')}>
              <Link href="/app/competitors" className={buttonClass('outline')}>
                {t('competitors.showAll')}
              </Link>
            </PageMessage>
          )}
        </>
      ) : (
        <p>{t(access.canEdit ? 'competitors.emptyEditor' : 'competitors.emptyReader')}</p>
      )}

      {waiting.length ? (
        <section aria-labelledby="waiting">
          <h2 id="waiting" className="text-lg font-semibold">
            {t('competitors.waiting')}
          </h2>
          <p className="mb-4 text-sm text-muted-foreground">{t('competitors.waitingText')}</p>
          <ul>
            {waiting.map((c) => (
              <li
                key={c.id}
                className="flex flex-wrap items-center justify-between gap-2 border-t border-border py-3"
              >
                <bdi className="min-w-0 break-words">{c.name}</bdi>
                <StateTag state={c.state} />
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </main>
  )
}

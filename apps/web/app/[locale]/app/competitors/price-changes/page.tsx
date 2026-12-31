import type { PriceChangePage } from '@cute-little-spy/api-client'
import type { Metadata } from 'next'
import { getTranslations, setRequestLocale } from 'next-intl/server'

import { LoadFailed, PageMessage } from '@/components/records/page-message'
import { Money, PriceChange } from '@/components/records/price-text'
import { buttonClass } from '@/components/ui/button'
import { Link } from '@/i18n/navigation'
import { ApiError } from '@/lib/api/errors'
import { formatDay, formatMonth, todayIn } from '@/lib/records/format'
import { readMonth } from '@/lib/records/market'
import { getApi, getPriceChanges, getTenant } from '@/lib/records/server'
import { companyHref } from '@/lib/records/types'
import { logCaught } from '@/lib/log'

const MAIN = 'flex flex-col gap-8 px-4 py-8 lg:px-12 lg:py-10'
const CELL = 'block py-1 align-middle lg:table-cell lg:border-t lg:py-3.5 lg:pe-4'
const COLUMNS = ['day', 'product', 'from', 'to', 'change'] as const

export async function generateMetadata({
  params
}: PageProps<'/[locale]/app/competitors/price-changes'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Dashboard.table.columns' })
  return { title: t('change') }
}

/** The records behind the dashboard's price changes of one month (FR-006). */
export default async function PriceChangesPage({
  params,
  searchParams
}: PageProps<'/[locale]/app/competitors/price-changes'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const t = await getTranslations({ locale, namespace: 'Records' })
  const search = await searchParams
  const cursor = typeof search.cursor === 'string' ? search.cursor : ''

  if (!(await getApi())) {
    return (
      <main className={MAIN}>
        <PageMessage level={1} title={t('page.signedOut')} text={t('page.signedOutText')} />
      </main>
    )
  }
  const month = readMonth(search.month, todayIn((await getTenant()).timezone))
  const href = { pathname: '/app/competitors/price-changes', query: { month } }
  let changes: PriceChangePage
  try {
    changes = await getPriceChanges(month, cursor)
  } catch (cause) {
    logCaught('price-changes', cause)
    const forbidden = cause instanceof ApiError && cause.problem.status === 403
    return (
      <main className={MAIN}>
        <LoadFailed forbidden={forbidden} again={`/${locale}${href.pathname}?month=${month}`} />
      </main>
    )
  }
  const { items, total, next_cursor: next } = changes

  return (
    <main className={MAIN}>
      <div>
        <h1 id="changes" className="text-xl font-semibold">
          {t('priceChanges.title', {
            count: total,
            month: formatMonth(locale, Date.parse(`${month}T00:00:00Z`))
          })}
        </h1>
        <p className="mt-2 text-sm text-muted-foreground">
          {t(total ? 'priceChanges.text' : 'priceChanges.empty')}
        </p>
      </div>
      {items.length ? (
        // The roles keep it a table for a screen reader where the phone layout
        // turns the cells into blocks.
        <table role="table" aria-labelledby="changes" className="block w-full text-sm lg:table">
          <thead role="rowgroup" className="sr-only lg:not-sr-only lg:table-header-group">
            <tr role="row" className="lg:border-b-2 lg:border-input">
              {COLUMNS.map((column) => (
                <th
                  key={column}
                  role="columnheader"
                  scope="col"
                  className="pb-2.5 text-start font-normal text-muted-foreground lg:pe-4"
                >
                  {t(`priceChanges.columns.${column}`)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody role="rowgroup" className="block lg:table-row-group">
            {items.map((c) => (
              <tr
                key={c.id}
                role="row"
                className="block border-t border-border py-3 lg:table-row lg:py-0"
              >
                <td role="cell" className={CELL}>
                  {formatDay(locale, c.effective_from)}
                </td>
                <th role="rowheader" scope="row" className={`${CELL} text-start font-normal`}>
                  <Link
                    href={`${companyHref(c.company_id)}/${c.product_id}`}
                    className="text-base font-semibold underline underline-offset-4"
                  >
                    <bdi>{c.product}</bdi>
                  </Link>
                  <span className="block text-muted-foreground">
                    <bdi>{c.company}</bdi>
                  </span>
                </th>
                <td role="cell" className={CELL}>
                  {/* The headings are not drawn on a phone. */}
                  <span aria-hidden="true" className="text-muted-foreground lg:hidden">
                    {t('priceChanges.columns.from')}{' '}
                  </span>
                  <Money amount={c.previous_amount} currency={c.currency} />
                </td>
                <td role="cell" className={CELL}>
                  <span aria-hidden="true" className="text-muted-foreground lg:hidden">
                    {t('priceChanges.columns.to')}{' '}
                  </span>
                  <Money amount={c.amount} currency={c.currency} />
                </td>
                <td role="cell" className={CELL}>
                  <PriceChange price={{ ...c, previous: null }} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      <nav aria-label={t('list.pages')} className="flex flex-wrap gap-3">
        <Link
          href={{ pathname: '/app', query: { period_start: month } }}
          className={buttonClass('outline')}
        >
          {t('page.toDashboard')}
        </Link>
        {cursor ? (
          <Link href={href} className={buttonClass('outline')}>
            {t('list.firstPage')}
          </Link>
        ) : null}
        {next ? (
          <Link
            href={{ ...href, query: { month, cursor: next } }}
            className={buttonClass('outline')}
          >
            {t('list.nextPage')}
          </Link>
        ) : null}
      </nav>
    </main>
  )
}

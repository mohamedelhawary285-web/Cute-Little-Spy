import type {
  Campaign,
  Price,
  PriceHistoryPage,
  Product,
  Promotion,
  StoreImage
} from '@cute-little-spy/api-client'
import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { getTranslations, setRequestLocale } from 'next-intl/server'

import { ProductCampaigns } from '@/components/records/product-campaigns'
import { LoadFailed, PageMessage } from '@/components/records/page-message'
import { PictureGallery } from '@/components/records/picture-gallery'
import { PictureUpload } from '@/components/records/picture-upload'
import { PriceForm } from '@/components/records/price-form'
import { PriceHistoryChart } from '@/components/records/price-history-chart'
import { Money, PriceChange, StateTag } from '@/components/records/price-text'
import { ProductForm } from '@/components/records/product-form'
import { RemoveForm } from '@/components/records/remove-form'
import { buttonClass } from '@/components/ui/button'
import { directionFor } from '@/i18n/direction'
import { Link } from '@/i18n/navigation'
import { loadAllCategories } from '@/lib/analysis/categories'
import { ApiError } from '@/lib/api/errors'
import { formatAmount, formatDay, todayIn } from '@/lib/records/format'
import {
  getAccess,
  getApi,
  getCampaigns,
  getCompany,
  getOffers,
  getPictures,
  getTenant
} from '@/lib/records/server'
import { companyHref, UUID } from '@/lib/records/types'
import { logCaught } from '@/lib/log'

const CELL = 'border-t border-border py-3.5 pe-3 align-middle'
/** A record someone is reviewing cannot be changed (spec 005). */
const OPEN = ['draft', 'correction_requested']

export async function generateMetadata({
  params
}: PageProps<'/[locale]/app/competitors/[id]/products/[productId]'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Records' })
  return { title: t('history.heading') }
}

/** One product: its price now, how it moved and where we saw it (FR-063). */
export default async function ProductPage({
  params,
  searchParams
}: PageProps<'/[locale]/app/competitors/[id]/products/[productId]'>) {
  const { locale, id, productId } = await params
  setRequestLocale(locale)
  if (!UUID.test(productId)) notFound()
  const t = await getTranslations({ locale, namespace: 'Records' })
  const { cursor: asked } = await searchParams
  const cursor = typeof asked === 'string' ? asked : ''
  const listHref = companyHref(id)
  const href = `${listHref}/${productId}`

  const api = await getApi()
  if (!api) {
    return (
      <main className="px-4 py-8 lg:px-12 lg:py-10">
        <PageMessage level={1} title={t('page.signedOut')} text={t('page.signedOutText')} />
      </main>
    )
  }

  const access = await getAccess()
  let company
  let product: Product
  let newest: PriceHistoryPage
  let shown: PriceHistoryPage
  let waiting: Price[] = []
  let pictures: StoreImage[]
  let campaigns: Campaign[] = []
  let offers: Promotion[] = []
  try {
    const history = (query: { limit: number; cursor?: string }) =>
      api.client.call('product_price_history_products__id__price_history_get', {
        pathParams: { id: productId },
        query
      })
    ;[company, product, newest, pictures] = await Promise.all([
      getCompany(id),
      api.client.call('read_product_products__id__get', { pathParams: { id: productId } }),
      history({ limit: 200 }),
      getPictures({ product_id: productId })
    ])
    shown = cursor ? await history({ limit: 200, cursor }) : newest
    // A Field Supervisor may not read them (D66), so they are not asked for.
    if (access.canAnalyse) {
      ;[campaigns, offers] = await Promise.all([getCampaigns(id), getOffers(id)])
    }
    if (access.canEdit) {
      const all = await api.client.call('list_prices_prices_get', {
        query: { product_id: productId, review_state: 'any', limit: 200 }
      })
      waiting = (all as { items: Price[] }).items.filter((p) => p.review_state !== 'approved')
    }
  } catch (cause) {
    logCaught('product', cause)
    const status = cause instanceof ApiError ? cause.problem.status : 0
    if (status === 404) notFound()
    return (
      <main className="px-4 py-8 lg:px-12 lg:py-10">
        <LoadFailed forbidden={status === 403} again={`/${locale}${href}`} />
      </main>
    )
  }
  if (!company || product.company_id !== company.id) notFound()

  const [tenant, categories] = await Promise.all([
    getTenant(),
    access.canEdit ? loadAllCategories(api.client) : []
  ])
  const today = todayIn(tenant.timezone)
  const current = newest.items.find((p) => p.is_current) ?? null
  // One axis holds one currency: the one in use now, or the newest.
  const currency = current?.currency ?? newest.items[0]?.currency ?? tenant.currency
  const points = newest.items
    .filter((p) => p.currency === currency)
    .map((p) => ({ day: p.effective_from, amount: p.amount }))
    .reverse()
  const mixed = points.length < newest.items.length
  const money = (p: { amount: string; currency: string }) =>
    `${p.currency}\u00a0${formatAmount(locale, p.amount, p.currency)}`
  const seen = (p: Pick<Price, 'source_kind' | 'source_locator'>) => (
    <>
      {p.source_kind ? t(`source.${p.source_kind}`) : null}
      {p.source_locator ? (
        <span className="block break-words text-muted-foreground">
          <bdi>{p.source_locator}</bdi>
        </span>
      ) : null}
      {!p.source_kind && !p.source_locator ? (
        <span className="text-muted-foreground">{t('source.none')}</span>
      ) : null}
    </>
  )
  const approved = product.review_state === 'approved'
  const actions = (p: Parameters<typeof PriceForm>[0]['price'], canRemove: boolean) => (
    <div className="flex flex-wrap items-center gap-x-4">
      <PriceForm product={product} today={today} currency={currency} price={p} />
      {canRemove ? (
        <RemoveForm kind="price" id={p!.id} what={money(p!)} approved={p!.approved} />
      ) : null}
    </div>
  )
  const head = (columns: readonly string[]) => (
    <thead>
      <tr className="border-b-2 border-input">
        {columns.map((c) => (
          <th
            key={c}
            scope="col"
            className="pb-2.5 pe-3 text-start align-bottom font-normal text-muted-foreground"
          >
            {t(`history.columns.${c}`)}
          </th>
        ))}
        {access.canEdit ? (
          <th scope="col" className="pb-2.5">
            <span className="sr-only">{t('actions')}</span>
          </th>
        ) : null}
      </tr>
    </thead>
  )

  return (
    <main className="flex flex-col gap-10 px-4 py-8 lg:px-12 lg:py-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <Link
            href={listHref}
            className="text-sm text-muted-foreground underline underline-offset-4"
          >
            {t('product.all', { company: company.name })}
          </Link>
          <h1 className="mt-2 text-xl font-semibold">
            <bdi>{product.name}</bdi>
          </h1>
          <p className="text-sm text-muted-foreground">
            {product.category ? (
              <span className="block">
                <bdi>{product.category}</bdi>
              </span>
            ) : null}
            <span>
              {t('product.sku')}: <bdi>{product.sku}</bdi>
            </span>
          </p>
          {approved ? null : (
            <p className="mt-2">
              <StateTag state={product.review_state} />
            </p>
          )}
          <div className="mt-3 flex flex-wrap items-baseline gap-x-5 gap-y-1">
            {current ? (
              <>
                <Money
                  amount={current.amount}
                  currency={current.currency}
                  className="text-2xl font-light"
                />
                <PriceChange price={current} />
                <span className="text-sm text-muted-foreground">
                  {t('since', { day: formatDay(locale, current.effective_from) })}
                </span>
              </>
            ) : (
              <p>{t('noPrice')}</p>
            )}
          </div>
        </div>
        {access.canEdit ? (
          <div className="flex flex-wrap items-center gap-3">
            {approved || OPEN.includes(product.review_state) ? (
              <>
                <ProductForm
                  company={company}
                  categories={categories.map((c) => c.name)}
                  product={{ ...product, approved }}
                />
                {!approved || access.canRemoveApproved ? (
                  <RemoveForm
                    kind="product"
                    id={product.id}
                    what={product.name}
                    approved={approved}
                    companyId={company.id}
                  />
                ) : null}
              </>
            ) : null}
            <PriceForm
              product={product}
              today={today}
              currency={currency}
              lastPrice={current}
              look="primary"
            />
          </div>
        ) : null}
      </div>

      {waiting.length ? (
        <section aria-labelledby="waiting">
          <h2 id="waiting" className="mb-4 text-lg font-semibold">
            {t('history.waiting')}
          </h2>
          <div className="relative overflow-x-auto">
            <table className="w-full min-w-160 text-sm">
              {head(['since', 'price', 'state', 'seen'])}
              <tbody>
                {waiting.map((p) => (
                  <tr key={p.id}>
                    <td className={CELL}>{formatDay(locale, p.effective_from)}</td>
                    <td className={CELL}>
                      <Money amount={p.amount} currency={p.currency} />
                    </td>
                    <td className={CELL}>
                      <StateTag state={p.review_state} />
                    </td>
                    <td className={CELL}>{seen(p)}</td>
                    <td className={CELL}>
                      {OPEN.includes(p.review_state)
                        ? actions({ ...p, approved: false }, true)
                        : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {newest.total === 0 ? (
        <PageMessage
          title={t('history.empty')}
          text={access.canEdit ? t('history.emptyEditor') : t('history.emptyReader')}
        />
      ) : (
        <section aria-label={t('history.heading')} className="flex flex-col gap-6">
          <PriceHistoryChart
            points={points}
            currency={currency}
            today={today}
            locale={locale}
            dir={directionFor(locale)}
            isOwn={company.isOwn}
            labels={{
              heading: t('history.heading'),
              note: mixed ? t('history.noteMixed', { currency }) : t('history.note', { currency }),
              price: t('price.amount')
            }}
          />
          <div className="relative overflow-x-auto">
            <table aria-label={t('history.table')} className="w-full min-w-160 text-sm">
              {head(['since', 'price', 'change', 'seen'])}
              <tbody>
                {shown.items.map((p) => (
                  <tr key={p.id}>
                    <td className={CELL}>
                      {p.upcoming
                        ? t('history.startsOn', { day: formatDay(locale, p.effective_from) })
                        : formatDay(locale, p.effective_from)}
                    </td>
                    <td className={CELL}>
                      <Money amount={p.amount} currency={p.currency} />
                      {p.is_current ? (
                        <span className="block text-xs text-muted-foreground">
                          {t('history.current')}
                        </span>
                      ) : null}
                    </td>
                    <td className={CELL}>
                      <PriceChange price={p} />
                    </td>
                    <td className={CELL}>{seen(p)}</td>
                    {access.canEdit ? (
                      <td className={CELL}>
                        {actions({ ...p, approved: true }, access.canRemoveApproved)}
                      </td>
                    ) : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {cursor || shown.next_cursor ? (
            <nav aria-label={t('list.pages')} className="flex gap-3">
              {cursor ? (
                <Link href={href} className={buttonClass('outline')}>
                  {t('list.firstPage')}
                </Link>
              ) : null}
              {shown.next_cursor ? (
                <Link
                  href={{ pathname: href, query: { cursor: shown.next_cursor } }}
                  className={buttonClass('outline')}
                >
                  {t('list.nextPage')}
                </Link>
              ) : null}
            </nav>
          ) : null}
        </section>
      )}

      {access.canAnalyse ? (
        <ProductCampaigns
          company={company}
          productId={product.id}
          campaigns={campaigns}
          offers={offers}
          // The list is newest first and holds 200 prices, so this is the
          // first price of any product with fewer.
          since={newest.items.at(-1)?.effective_from ?? null}
          today={today}
        />
      ) : null}

      <section aria-labelledby="pictures" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <h2 id="pictures" className="text-lg font-semibold">
            {t('pictures.label')}
          </h2>
          {access.canEdit ? (
            <PictureUpload
              look="outline"
              subject={{ product_id: product.id }}
              name={product.name}
              today={today}
            />
          ) : null}
        </div>
        {pictures.length ? (
          <PictureGallery pictures={pictures} access={access} today={today} />
        ) : (
          <p className="text-sm">
            {t(access.canEdit ? 'pictures.noneEditor' : 'pictures.noneReader')}
          </p>
        )}
      </section>
    </main>
  )
}

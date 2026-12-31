import type { ProductPricePage } from '@cute-little-spy/api-client'
import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import Image from 'next/image'
import { getTranslations, setRequestLocale } from 'next-intl/server'

import { LoadFailed, PageMessage } from '@/components/records/page-message'
import { PriceForm } from '@/components/records/price-form'
import { ChangeLine, Money, PriceChange, StateTag } from '@/components/records/price-text'
import { ProductForm } from '@/components/records/product-form'
import { buttonClass } from '@/components/ui/button'
import { Link } from '@/i18n/navigation'
import { loadAllCategories } from '@/lib/analysis/categories'
import { ApiError } from '@/lib/api/errors'
import { changeOf, formatDay, scaleFor, todayIn } from '@/lib/records/format'
import { getAccess, getApi, getCompany, getPictures, getTenant } from '@/lib/records/server'
import { companyHref, UUID } from '@/lib/records/types'
import { logCaught, orElse } from '@/lib/log'

const CHANGES = ['up', 'down', 'none'] as const
const CONTROL = 'min-h-11 w-full rounded-md border border-input bg-card px-3 text-base'
const CELL = 'block py-1 align-middle lg:table-cell lg:border-t lg:py-3.5 lg:pe-3'

export async function generateMetadata({
  params
}: PageProps<'/[locale]/app/competitors/[id]/products'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Shell' })
  return { title: t('tabs.products') }
}

/** What a company sells, with current prices (US12, FR-062). */
export default async function ProductsPage({
  params,
  searchParams
}: PageProps<'/[locale]/app/competitors/[id]/products'>) {
  const { locale, id } = await params
  setRequestLocale(locale)
  const t = await getTranslations({ locale, namespace: 'Records' })
  const search = await searchParams
  const one = (name: string) => {
    const value = search[name]
    return typeof value === 'string' ? value : ''
  }
  const q = one('q').trim().slice(0, 200)
  const category = UUID.test(one('category')) ? one('category') : ''
  const change = CHANGES.find((c) => c === one('change')) ?? ''
  const cursor = one('cursor')
  const filtered = Boolean(q || category || change)
  const href = companyHref(id)

  const api = await getApi()
  if (!api) {
    return (
      <main className="px-4 py-8 lg:px-12 lg:py-10">
        <PageMessage level={1} title={t('page.signedOut')} text={t('page.signedOutText')} />
      </main>
    )
  }

  let company
  let products: ProductPricePage
  try {
    company = await getCompany(id)
    if (company) {
      products = await api.client.call('list_product_prices_product_prices_get', {
        query: {
          company_id: id,
          ...(q ? { q } : {}),
          ...(category ? { category_id: category } : {}),
          ...(change ? { change } : {}),
          ...(cursor ? { cursor } : {})
        }
      })
    }
  } catch (cause) {
    logCaught('products', cause)
    const forbidden = cause instanceof ApiError && cause.problem.status === 403
    return (
      <main className="px-4 py-8 lg:px-12 lg:py-10">
        <LoadFailed forbidden={forbidden} again={`/${locale}${href}`} />
      </main>
    )
  }
  if (!company) notFound()

  const [access, tenant, categories, pictures] = await Promise.all([
    getAccess(),
    getTenant(),
    loadAllCategories(api.client),
    // Beside the names only, so the list does not wait for them to work.
    getPictures({ company_id: id }).catch(orElse('product-pictures', []))
  ])
  // Newest first, so the first of a product is the one to show.
  const pictureOf = (product: string) =>
    pictures.find((p) => p.product_id === product && p.review_state === 'approved' && p.src)
  const { items, total, next_cursor: next } = products!
  const today = todayIn(tenant.timezone)
  const scale = scaleFor(items.map((i) => i.change_pct))
  // Only when the whole list is here can it say which change was the latest.
  const latest =
    !filtered && !cursor && !next
      ? items
          .filter((i) => i.current && Number(i.change ?? 0) !== 0)
          .map((i) => i.current!.effective_from)
          .sort()
          .at(-1)
      : undefined
  const pageHref = (to?: string) => ({
    pathname: href,
    query: {
      ...(q ? { q } : {}),
      ...(category ? { category } : {}),
      ...(change ? { change } : {}),
      ...(to ? { cursor: to } : {})
    }
  })
  const addProduct = access.canEdit ? (
    <ProductForm company={company} categories={categories.map((c) => c.name)} />
  ) : null

  return (
    <main className="flex flex-col gap-8 px-4 py-8 lg:gap-10 lg:px-12 lg:py-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">
            {t.rich('list.title', { company: company.name, name: (c) => <bdi>{c}</bdi> })}
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            {t('list.count', { count: total })}
            {latest ? ` ${t('list.latest', { day: formatDay(locale, latest) })}` : null}
          </p>
        </div>
        {/* An empty list offers the same button beside its explanation. */}
        {total > 0 || filtered ? addProduct : null}
      </div>

      {total > 0 || filtered ? (
        <form
          action={`/${locale}${href}`}
          role="search"
          className="flex flex-wrap items-end gap-4 text-sm"
        >
          <label className="flex w-full flex-col gap-1 sm:w-56">
            {t('list.find')}
            <input type="search" name="q" dir="auto" defaultValue={q} className={CONTROL} />
          </label>
          <label className="flex w-full flex-col gap-1 sm:w-56">
            {t('product.category')}
            <select name="category" defaultValue={category} className={CONTROL}>
              <option value="">{t('list.allCategories')}</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <label className="flex w-full flex-col gap-1 sm:w-56">
            {t('list.change')}
            <select name="change" defaultValue={change} className={CONTROL}>
              <option value="">{t('list.anyChange')}</option>
              {CHANGES.map((c) => (
                <option key={c} value={c}>
                  {t(`list.changes.${c}`)}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" className={buttonClass('outline')}>
            {t('list.show')}
          </button>
        </form>
      ) : null}

      {items.length === 0 ? (
        filtered ? (
          <PageMessage title={t('list.noMatch')} text={t('list.noMatchText')}>
            <Link href={href} className={buttonClass('outline')}>
              {t('list.showAll')}
            </Link>
          </PageMessage>
        ) : (
          <PageMessage
            logo
            title={t('list.empty')}
            text={access.canEdit ? t('list.emptyEditor') : t('list.emptyReader')}
          >
            {addProduct}
          </PageMessage>
        )
      ) : (
        // The roles keep it a table for a screen reader where the phone layout
        // turns the cells into blocks.
        <table role="table" aria-label={t('list.table')} className="block w-full lg:table">
          <thead role="rowgroup" className="sr-only text-sm lg:not-sr-only lg:table-header-group">
            <tr role="row" className="lg:border-b-2 lg:border-input">
              {(['name', 'price', 'change'] as const).map((column) => (
                <th
                  key={column}
                  role="columnheader"
                  scope="col"
                  className="pb-2.5 text-start align-bottom font-normal text-muted-foreground lg:pe-3"
                >
                  {t(`list.columns.${column}`)}
                  {column === 'change' ? (
                    <span aria-hidden="true" className="flex justify-between text-xs">
                      <span>{t('list.scaleDown', { pct: scale })}</span>
                      <span>{t('list.scaleUp', { pct: scale })}</span>
                    </span>
                  ) : null}
                </th>
              ))}
              {access.canEdit ? (
                <th role="columnheader" scope="col" className="pb-2.5">
                  <span className="sr-only">{t('actions')}</span>
                </th>
              ) : null}
            </tr>
          </thead>
          <tbody role="rowgroup" className="block lg:table-row-group">
            {items.map(({ product, current, previous, awaiting_review, ...moved }) => {
              const picture = pictureOf(product.id)
              return (
                <tr
                  key={product.id}
                  role="row"
                  className="block border-t border-border py-4 lg:table-row lg:py-0"
                >
                  <th role="rowheader" scope="row" className={`${CELL} text-start font-normal`}>
                    <span className="flex items-center gap-4">
                      {picture ? (
                        <Image
                          src={picture.src!}
                          alt=""
                          width={64}
                          height={64}
                          unoptimized
                          className="size-16 shrink-0 rounded-sm bg-muted object-cover"
                        />
                      ) : (
                        <span aria-hidden="true" className="size-16 shrink-0 rounded-sm bg-muted" />
                      )}
                      <span className="min-w-0">
                        <Link
                          href={`${href}/${product.id}`}
                          className="font-semibold underline-offset-4 hover:underline"
                        >
                          <bdi>{product.name}</bdi>
                        </Link>
                        {product.category ? (
                          <span className="block text-sm text-muted-foreground">
                            <bdi>{product.category}</bdi>
                          </span>
                        ) : null}
                        {product.review_state !== 'approved' ? (
                          <span className="mt-1 block">
                            <StateTag state={product.review_state} />
                          </span>
                        ) : null}
                      </span>
                    </span>
                  </th>
                  <td role="cell" className={CELL}>
                    {current ? (
                      <>
                        <Money
                          amount={current.amount}
                          currency={current.currency}
                          className="text-lg"
                        />
                        <span className="block text-xs text-muted-foreground">
                          {t('since', { day: formatDay(locale, current.effective_from) })}
                        </span>
                      </>
                    ) : (
                      <span className="text-sm">{t('noPrice')}</span>
                    )}
                  </td>
                  <td role="cell" className={CELL}>
                    {current ? (
                      <>
                        <ChangeLine change={changeOf(moved)} scale={scale} isOwn={company.isOwn} />
                        <PriceChange price={{ ...moved, previous, currency: current.currency }} />
                      </>
                    ) : null}
                  </td>
                  {access.canEdit ? (
                    <td role="cell" className={`${CELL} lg:text-end`}>
                      <div className="inline-flex flex-col gap-2 lg:items-end">
                        <PriceForm
                          product={product}
                          today={today}
                          currency={current?.currency ?? tenant.currency}
                          lastPrice={current}
                          look={current ? 'outline' : 'primary'}
                        />
                        {awaiting_review ? <StateTag state="awaiting" /> : null}
                      </div>
                    </td>
                  ) : null}
                </tr>
              )
            })}
          </tbody>
        </table>
      )}

      {cursor || next ? (
        <nav aria-label={t('list.pages')} className="flex gap-3">
          {cursor ? (
            <Link href={pageHref()} className={buttonClass('outline')}>
              {t('list.firstPage')}
            </Link>
          ) : null}
          {next ? (
            <Link href={pageHref(next)} className={buttonClass('outline')}>
              {t('list.nextPage')}
            </Link>
          ) : null}
        </nav>
      ) : null}
    </main>
  )
}

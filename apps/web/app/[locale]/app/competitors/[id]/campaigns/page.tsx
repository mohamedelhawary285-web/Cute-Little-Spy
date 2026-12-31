import type { Campaign, Promotion } from '@cute-little-spy/api-client'
import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { getTranslations, setRequestLocale } from 'next-intl/server'

import { CampaignForm } from '@/components/records/campaign-form'
import { Dates, StatusTag } from '@/components/records/campaign-text'
import { CampaignTimeline } from '@/components/records/campaign-timeline'
import { CONTROL } from '@/components/records/form-dialog'
import { OfferLine } from '@/components/records/offer-line'
import { OpenAt } from '@/components/records/open-at'
import { LoadFailed, PageMessage } from '@/components/records/page-message'
import { Money, StateTag } from '@/components/records/price-text'
import { PromotionForm } from '@/components/records/promotion-form'
import { RemoveForm } from '@/components/records/remove-form'
import { buttonClass } from '@/components/ui/button'
import { Link } from '@/i18n/navigation'
import { ApiError } from '@/lib/api/errors'
import {
  overlaps,
  periodChoices,
  readPeriod,
  spanAround,
  spanOf,
  statusOf,
  STATUSES,
  type Status
} from '@/lib/records/campaigns'
import { formatDay, formatMonth, formatMonths, todayIn } from '@/lib/records/format'
import {
  getAccess,
  getApi,
  getCampaigns,
  getCompany,
  getOffers,
  getOfferSubjects,
  getRegions,
  getTenant
} from '@/lib/records/server'
import { companyHref } from '@/lib/records/types'
import { logCaught } from '@/lib/log'

/** A record someone is reviewing cannot be changed (spec 005). */
const OPEN = ['approved', 'draft', 'correction_requested']
const CELL = 'block py-1 lg:table-cell lg:border-t lg:border-border lg:py-4 lg:pe-4 lg:align-top'

export async function generateMetadata({
  params
}: PageProps<'/[locale]/app/competitors/[id]/campaigns'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Shell' })
  return { title: t('tabs.campaigns') }
}

/** What a company advertises and offers, and when (US2). */
export default async function CampaignsPage({
  params,
  searchParams
}: PageProps<'/[locale]/app/competitors/[id]/campaigns'>) {
  const { locale, id } = await params
  setRequestLocale(locale)
  const t = await getTranslations({ locale, namespace: 'Records' })
  const asked = await searchParams
  const href = companyHref(id, 'campaigns')

  const api = await getApi()
  if (!api) {
    return (
      <main className="px-4 py-8 lg:px-12 lg:py-10">
        <PageMessage level={1} title={t('page.signedOut')} text={t('page.signedOutText')} />
      </main>
    )
  }

  let company
  let campaigns: Campaign[] = []
  let offers: Promotion[] = []
  try {
    company = await getCompany(id)
    if (company) [campaigns, offers] = await Promise.all([getCampaigns(id), getOffers(id)])
  } catch (cause) {
    logCaught('campaigns', cause)
    const forbidden = cause instanceof ApiError && cause.problem.status === 403
    return (
      <main className="px-4 py-8 lg:px-12 lg:py-10">
        <LoadFailed forbidden={forbidden} again={`/${locale}${href}`} />
      </main>
    )
  }
  if (!company) notFound()

  const access = await getAccess()
  const [tenant, subjects, regions] = await Promise.all([
    getTenant(),
    getOfferSubjects(id, access.canEdit),
    access.canEdit ? getRegions(locale) : null
  ])
  const today = todayIn(tenant.timezone)
  const names = { ...subjects, campaigns, regions: regions ?? [] }

  const status = STATUSES.find((s) => s === asked.status) ?? ''
  const channel = typeof asked.channel === 'string' ? asked.channel : ''
  const period = readPeriod(asked.period)
  const span = spanOf(period, today)
  const recent = spanOf('', today)!

  // The headline counts what is approved, whatever is chosen below.
  const approved = campaigns.filter((c) => c.review_state === 'approved')
  const having = (s: Status) => approved.filter((c) => statusOf(c, today) === s)
  const coming = having('upcoming')
  const nextDay = coming.map((c) => c.starts_on).sort()[0]
  const waiting = campaigns.length - approved.length

  const inView = (r: Campaign | Promotion) =>
    (!span || overlaps(r, span)) && (!status || statusOf(r, today) === status)
  const order = (r: Campaign) => STATUSES.indexOf(statusOf(r, today))
  const shown = campaigns
    .filter((c) => inView(c) && (!channel || c.channel === channel))
    .sort((a, b) => order(a) - order(b))
  // The line holds what is approved, like the headline; the table holds both.
  const line = span ?? spanAround(approved, today)
  const drawn = shown.filter((c) => c.review_state === 'approved' && overlaps(c, line))
  const isShown = new Set(shown.map((c) => c.id))
  const channelOf = new Map(campaigns.map((c) => [c.id, c.channel]))
  const others = offers.filter(
    (o) =>
      inView(o) &&
      !(o.campaign_id && isShown.has(o.campaign_id)) &&
      (!channel || channelOf.get(o.campaign_id ?? '') === channel)
  )

  const channels = [...new Set(campaigns.map((c) => c.channel))].sort((a, b) =>
    a.localeCompare(b, locale)
  )
  const { months, years } = periodChoices(today, period)
  const monthName = (day: string) => formatMonth(locale, Date.parse(`${day}T00:00:00Z`))

  const canChange = (state: string) => access.canEdit && OPEN.includes(state)
  const canRemove = (state: string) =>
    canChange(state) && (state !== 'approved' || access.canRemoveApproved)
  const newOffer = (campaign?: Campaign) => (
    <PromotionForm
      company={company}
      subjects={names}
      today={today}
      currency={tenant.currency}
      campaign={campaign && { ...campaign }}
    />
  )
  const add = access.canEdit ? (
    <div className="flex flex-wrap items-start gap-3">
      {newOffer()}
      <CampaignForm
        company={company}
        channels={channels}
        today={today}
        currency={tenant.currency}
      />
    </div>
  ) : null
  const offerLine = (offer: Promotion, within?: Campaign) => (
    <OfferLine key={offer.id} offer={offer} names={names} within={within} today={today}>
      {canChange(offer.review_state) ? (
        <span className="flex flex-wrap gap-x-4">
          <PromotionForm
            company={company}
            subjects={names}
            today={today}
            currency={tenant.currency}
            offer={{ ...offer, approved: offer.review_state === 'approved' }}
          />
          {canRemove(offer.review_state) ? (
            <RemoveForm
              kind="offer"
              id={offer.id}
              what={offer.title}
              approved={offer.review_state === 'approved'}
            />
          ) : null}
        </span>
      ) : null}
    </OfferLine>
  )

  if (!campaigns.length && !offers.length) {
    return (
      <main className="flex flex-col gap-8 px-4 py-8 lg:px-12 lg:py-10">
        <h1 className="text-xl font-semibold">
          {t.rich('campaigns.title', {
            company: company.name,
            count: 0,
            name: (c) => <bdi>{c}</bdi>
          })}
        </h1>
        <PageMessage
          logo
          title={t('campaigns.empty')}
          text={t(access.canEdit ? 'campaigns.emptyEditor' : 'campaigns.emptyReader')}
        >
          {add}
        </PageMessage>
      </main>
    )
  }

  return (
    <main className="flex flex-col gap-8 px-4 py-8 lg:gap-10 lg:px-12 lg:py-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">
            {t.rich('campaigns.title', {
              company: company.name,
              count: having('running').length,
              name: (c) => <bdi>{c}</bdi>
            })}
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            {nextDay
              ? t('campaigns.next', { count: coming.length, day: formatDay(locale, nextDay) })
              : null}{' '}
            {waiting ? t('campaigns.waiting', { count: waiting }) : null}
          </p>
        </div>
        {add}
      </div>

      <form
        action={`/${locale}${href}`}
        role="search"
        className="flex flex-wrap items-end gap-4 text-sm"
      >
        <label className="flex w-full flex-col gap-1 sm:w-56">
          {t('campaigns.status')}
          <select name="status" defaultValue={status} className={CONTROL}>
            <option value="">{t('campaigns.anyStatus')}</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {t(`status.${s}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex w-full flex-col gap-1 sm:w-56">
          {t('campaigns.channel')}
          <select name="channel" defaultValue={channel} className={CONTROL}>
            <option value="">{t('campaigns.anyChannel')}</option>
            {channels.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
        <label className="flex w-full flex-col gap-1 sm:w-56">
          {t('campaigns.period')}
          <select name="period" defaultValue={period} className={CONTROL}>
            <option value="">{formatMonths(locale, recent.from, recent.to)}</option>
            <option value="all">{t('campaigns.always')}</option>
            <optgroup label={t('campaigns.months')}>
              {months.map((m) => (
                <option key={m} value={m}>
                  {monthName(`${m}-01`)}
                </option>
              ))}
            </optgroup>
            <optgroup label={t('campaigns.years')}>
              {years.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </optgroup>
          </select>
        </label>
        <button type="submit" className={buttonClass('outline')}>
          {t('campaigns.show')}
        </button>
      </form>

      {drawn.length ? <CampaignTimeline campaigns={drawn} span={line} today={today} /> : null}

      {shown.length ? (
        // The roles keep it a table for a screen reader where the phone layout
        // turns the cells into blocks.
        <table
          role="table"
          aria-label={t('campaigns.table')}
          className="block w-full text-sm lg:table"
        >
          <thead role="rowgroup" className="sr-only lg:not-sr-only lg:table-header-group">
            <tr role="row" className="lg:border-b-2 lg:border-input">
              {(['name', 'status', 'dates', 'offers'] as const).map((column) => (
                <th
                  key={column}
                  role="columnheader"
                  scope="col"
                  className="pb-2.5 text-start font-normal text-muted-foreground lg:pe-4"
                >
                  {t(`campaigns.columns.${column}`)}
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
            {shown.map((c) => {
              const its = offers.filter((o) => o.campaign_id === c.id)
              const visible = its.filter(inView)
              return (
                <tr
                  key={c.id}
                  id={`campaign-${c.id}`}
                  role="row"
                  // Not a stop for the Tab key; OpenAt goes to it.
                  tabIndex={-1}
                  className="block scroll-mt-4 border-t border-border py-4 target:bg-muted focus:bg-muted lg:table-row lg:py-0"
                >
                  <th role="rowheader" scope="row" className={`${CELL} text-start font-normal`}>
                    <span className="block text-base font-semibold break-words">
                      <bdi>{c.name}</bdi>
                    </span>
                    <span className="block text-muted-foreground">
                      <bdi>{c.channel}</bdi>
                    </span>
                    {c.objective ? (
                      <span className="block break-words">
                        <bdi>{c.objective}</bdi>
                      </span>
                    ) : null}
                    {c.review_state === 'approved' ? null : (
                      <span className="mt-1 block">
                        <StateTag state={c.review_state} />
                      </span>
                    )}
                  </th>
                  <td role="cell" className={CELL}>
                    <StatusTag record={c} today={today} />
                  </td>
                  <td role="cell" className={CELL}>
                    <Dates record={c} today={today} />
                    {c.spend_estimate !== null && c.currency ? (
                      <span className="mt-1 block text-muted-foreground">
                        {t.rich('campaigns.spent', {
                          money: () => <Money amount={c.spend_estimate!} currency={c.currency!} />
                        })}
                      </span>
                    ) : null}
                  </td>
                  <td role="cell" className={CELL}>
                    {visible.length ? (
                      <div className="flex flex-col gap-3">
                        {visible.map((o) => offerLine(o, c))}
                      </div>
                    ) : (
                      <span className="text-muted-foreground">
                        {t(its.length ? 'campaigns.hiddenOffers' : 'campaigns.noOffers')}
                      </span>
                    )}
                  </td>
                  {access.canEdit ? (
                    <td role="cell" className={CELL}>
                      <div className="flex flex-wrap gap-x-4 lg:flex-col lg:items-start">
                        {newOffer(c)}
                        {canChange(c.review_state) ? (
                          <CampaignForm
                            company={company}
                            channels={channels}
                            today={today}
                            currency={tenant.currency}
                            campaign={{ ...c, approved: c.review_state === 'approved' }}
                          />
                        ) : null}
                        {canRemove(c.review_state) ? (
                          <RemoveForm
                            kind="campaign"
                            id={c.id}
                            what={c.name}
                            approved={c.review_state === 'approved'}
                          />
                        ) : null}
                      </div>
                    </td>
                  ) : null}
                </tr>
              )
            })}
          </tbody>
        </table>
      ) : others.length ? null : (
        <PageMessage title={t('campaigns.noMatch')} text={t('campaigns.noMatchText')}>
          <Link
            href={{ pathname: href, query: { period: 'all' } }}
            className={buttonClass('outline')}
          >
            {t('campaigns.showAll')}
          </Link>
        </PageMessage>
      )}

      <OpenAt />

      {others.length ? (
        <section aria-labelledby="other" className="flex flex-col gap-4">
          <div>
            <h2 id="other" className="text-lg font-semibold">
              {t('campaigns.other')}
            </h2>
            <p className="text-sm text-muted-foreground">{t('campaigns.otherText')}</p>
          </div>
          <ul className="divide-y divide-border border-y border-border text-sm">
            {others.map((o) => (
              <li key={o.id} className="flex flex-wrap items-start justify-between gap-4 py-4">
                {offerLine(o)}
                <span className="flex flex-wrap items-center gap-4">
                  <Dates record={o} today={today} />
                  <StatusTag record={o} today={today} />
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </main>
  )
}

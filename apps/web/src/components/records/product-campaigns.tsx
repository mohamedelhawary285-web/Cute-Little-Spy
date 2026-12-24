import type { Campaign, Promotion } from '@cute-little-spy/api-client'
import { useTranslations } from 'next-intl'

import { Link } from '@/i18n/navigation'
import { overlaps } from '@/lib/records/campaigns'
import { companyHref, type Company } from '@/lib/records/types'

import { Dates, StatusTag } from './campaign-text'
import { campaignHref, OfferLine } from './offer-line'
import { StateTag } from './price-text'

const CELL = 'border-t border-border py-3.5 pe-4 align-top'
const NO_NAMES = { campaigns: [], products: [], branches: [], regions: [] }

/**
 * What ran while this product had a price (spec 015 T040): every campaign of
 * its company from the first price on, with its offers on this product, and
 * the offers on it that belong to no campaign listed.
 */
export function ProductCampaigns({
  company,
  productId,
  campaigns,
  offers,
  since,
  today
}: {
  company: Company
  productId: string
  campaigns: Campaign[]
  offers: Promotion[]
  /** The first day this product had a price; null when it has none. */
  since: string | null
  today: string
}) {
  const t = useTranslations('Records.campaigns')
  const here = offers.filter((o) => o.product_id === productId)
  // The newest price has no end, so the prices run from their first day on.
  const ran = campaigns.filter(
    (c) =>
      here.some((o) => o.campaign_id === c.id) ||
      (since !== null && overlaps(c, { from: since, to: '9999-12-31' }))
  )
  const alone = here.filter((o) => !ran.some((c) => c.id === o.campaign_id))
  const rows = [
    ...ran.map((c) => ({
      record: c,
      campaign: c,
      offers: here.filter((o) => o.campaign_id === c.id)
    })),
    ...alone.map((o) => ({ record: o, campaign: null, offers: [o] }))
  ].sort((a, b) => b.record.starts_on.localeCompare(a.record.starts_on))

  return (
    <section aria-labelledby="campaigns" className="flex flex-col gap-4">
      <div>
        <h2 id="campaigns" className="text-lg font-semibold">
          {t('onProduct')}
        </h2>
        <p className="text-sm text-muted-foreground">
          {rows.length ? t('onProductText', { company: company.name }) : t('noneOnProduct')}
        </p>
      </div>
      {rows.length ? (
        <div className="relative overflow-x-auto">
          <table aria-labelledby="campaigns" className="w-full min-w-160 text-sm">
            <thead>
              <tr className="border-b-2 border-input">
                {[t('columns.name'), t('columns.status'), t('columns.dates'), t('offersHere')].map(
                  (column) => (
                    <th
                      key={column}
                      scope="col"
                      className="pe-4 pb-2.5 text-start font-normal text-muted-foreground"
                    >
                      {column}
                    </th>
                  )
                )}
              </tr>
            </thead>
            <tbody>
              {rows.map(({ record, campaign, offers: its }) => (
                <tr key={record.id}>
                  <td className={CELL}>
                    {campaign ? (
                      <Link
                        href={campaignHref(company.id, campaign.id)}
                        className="font-semibold underline underline-offset-4"
                      >
                        <bdi>{campaign.name}</bdi>
                      </Link>
                    ) : (
                      <NoCampaign />
                    )}
                    {campaign && campaign.review_state !== 'approved' ? (
                      <span className="mt-1 block">
                        <StateTag state={campaign.review_state} />
                      </span>
                    ) : null}
                  </td>
                  <td className={CELL}>
                    <StatusTag record={record} today={today} />
                  </td>
                  <td className={CELL}>
                    <Dates record={record} today={today} />
                  </td>
                  <td className={CELL}>
                    {its.length ? (
                      <div className="flex flex-col gap-3">
                        {its.map((o) => (
                          <OfferLine
                            key={o.id}
                            offer={o}
                            names={NO_NAMES}
                            within={record}
                            today={today}
                          />
                        ))}
                      </div>
                    ) : (
                      <span className="text-muted-foreground">{t('noneHere')}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <Link
        href={companyHref(company.id, 'campaigns')}
        className="self-start text-sm underline underline-offset-4"
      >
        {t('all', { company: company.name })}
      </Link>
    </section>
  )
}

function NoCampaign() {
  const t = useTranslations('Records.offer')
  return <span className="text-muted-foreground">{t('noCampaign')}</span>
}

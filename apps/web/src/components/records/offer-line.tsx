import type { Promotion } from '@cute-little-spy/api-client'
import { useTranslations } from 'next-intl'
import type { ReactNode } from 'react'

import { Link } from '@/i18n/navigation'
import type { Dated } from '@/lib/records/campaigns'
import { companyHref, type Choice } from '@/lib/records/types'

import { Benefit, Dates } from './campaign-text'
import { StateTag } from './price-text'

/** The page of a campaign's company, opened at that campaign whenever it runs. */
export const campaignHref = (companyId: string, id: string) => ({
  pathname: companyHref(companyId, 'campaigns'),
  query: { period: 'all' },
  hash: `campaign-${id}`
})

/** One offer in words, with the ways to its product and its campaign. */
export function OfferLine({
  offer,
  names,
  within,
  today,
  children
}: {
  offer: Promotion
  names: { campaigns: Choice[]; products: Choice[]; branches: Choice[]; regions: Choice[] }
  /** The campaign it is listed under: only what differs from it is said. */
  within?: Dated
  today: string
  children?: ReactNode
}) {
  const t = useTranslations('Records.offer')
  const named = (list: Choice[], id: string | null) => list.find((c) => c.id === id)
  const product = named(names.products, offer.product_id)
  const campaign = within ? undefined : named(names.campaigns, offer.campaign_id)
  const place = named(names.branches, offer.location_id) ?? named(names.regions, offer.region_id)
  const sameDays =
    within && within.starts_on === offer.starts_on && within.ends_on === offer.ends_on
  const link = 'underline underline-offset-4'
  return (
    <div className="flex flex-col items-start gap-0.5">
      <span className="font-semibold break-words">
        <bdi>{offer.title}</bdi>
      </span>
      <span>
        <Benefit offer={offer} />
        {product ? (
          <>
            {', '}
            {t.rich('on', {
              product: () => (
                <Link href={`${companyHref(offer.company_id)}/${product.id}`} className={link}>
                  <bdi>{product.name}</bdi>
                </Link>
              )
            })}
          </>
        ) : null}
      </span>
      {campaign ? (
        <span>
          {t.rich('partOf', {
            campaign: () => (
              <Link href={campaignHref(offer.company_id, campaign.id)} className={link}>
                <bdi>{campaign.name}</bdi>
              </Link>
            )
          })}
        </span>
      ) : null}
      {offer.location_id || offer.region_id ? (
        <span className="text-muted-foreground">
          {place ? t('onlyIn', { place: place.name }) : t('onlySome')}
        </span>
      ) : null}
      {within && !sameDays ? (
        <span className="text-muted-foreground">
          <Dates record={offer} today={today} />
        </span>
      ) : null}
      {offer.review_state === 'approved' ? null : <StateTag state={offer.review_state} />}
      {children}
    </div>
  )
}

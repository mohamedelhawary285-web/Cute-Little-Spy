import type { MarketSummary } from '@cute-little-spy/api-client'
import { useLocale, useTranslations } from 'next-intl'

import { Link } from '@/i18n/navigation'
import { formatDay } from '@/lib/records/format'
import { companyHref } from '@/lib/records/types'

import { Money } from './price-text'

type News = MarketSummary['latest_changes'][number]

function hrefOf({ kind, company_id: company, id, text_data: about }: News): string {
  if (kind === 'campaign') return `${companyHref(company, 'campaigns')}?period=all#campaign-${id}`
  if (about.product_id) return `${companyHref(company)}/${about.product_id}`
  return companyHref(company, 'branches')
}

/** One sentence for each thing that happened, the newest first. */
export function LatestChanges({ news }: { news: News[] }) {
  const t = useTranslations('Dashboard.news')
  const locale = useLocale()
  if (!news.length) return <p className="text-sm">{t('empty')}</p>
  return (
    <ol className="flex flex-col gap-3 text-sm">
      {news.map((n) => {
        const { name, direction, amount, currency } = n.text_data
        const sentence = n.kind === 'price' ? (direction ?? 'up') : n.kind
        return (
          <li key={`${n.kind}-${n.id}`} className="flex gap-4">
            <span className="w-28 shrink-0 text-muted-foreground">{formatDay(locale, n.on)}</span>
            <span className="min-w-0 break-words">
              {t.rich(sentence, {
                company: n.company,
                what: name,
                who: (c) => <bdi>{c}</bdi>,
                link: (c) => (
                  <Link href={hrefOf(n)} className="underline underline-offset-4">
                    <bdi>{c}</bdi>
                  </Link>
                ),
                price: () => (amount && currency ? <Money {...{ amount, currency }} /> : null)
              })}
            </span>
          </li>
        )
      })}
    </ol>
  )
}

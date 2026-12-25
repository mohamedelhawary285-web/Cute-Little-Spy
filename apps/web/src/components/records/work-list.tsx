import type { MarketSummary } from '@cute-little-spy/api-client'
import { useTranslations } from 'next-intl'

import { buttonClass } from '@/components/ui/button'
import { Link } from '@/i18n/navigation'
import { companyHref } from '@/lib/records/types'

type Work = NonNullable<MarketSummary['work']>
type Place = { href: string; name: string; page: 'products' | 'branches' | 'campaigns'; n: number }

/**
 * What waits for an editor, each with one action (US14 scenario 2). The action
 * opens the page where the records are; when they are on several pages it
 * opens the list of those.
 */
export function WorkList({ work }: { work: Work }) {
  const t = useTranslations('Dashboard.work')
  const at = (page: Place['page'], count: (c: Work['companies'][number]) => number): Place[] =>
    work.companies.flatMap((c) =>
      count(c) ? [{ href: companyHref(c.id, page), name: c.name, page, n: count(c) }] : []
    )
  const items = [
    {
      key: 'review',
      count: work.awaiting_review,
      places: [
        ...at('products', (c) => c.awaiting_products),
        ...at('branches', (c) => c.awaiting_branches),
        ...at('campaigns', (c) => c.awaiting_campaigns)
      ]
    },
    {
      key: 'location',
      count: work.branches_without_location,
      places: at('branches', (c) => c.branches_without_location)
    },
    {
      key: 'price',
      count: work.products_without_price,
      places: at('products', (c) => c.products_without_price)
    }
  ] as const
  const waiting = items.filter((i) => i.count > 0)
  if (!waiting.length) return <p className="text-sm">{t('nothing')}</p>

  return (
    <ul className="flex flex-col gap-3.5">
      {waiting.map(({ key, count, places }) => {
        const extra = key === 'review' ? work.awaiting_companies + work.awaiting_elsewhere : 0
        const only = places.length === 1 && !extra ? places[0]! : null
        return (
          <li key={key}>
            {only ? (
              <span className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
                <span>{t(`${key}.waiting`, { count })}</span>
                <Link href={only.href} className={buttonClass('primary')}>
                  {t(`${key}.action`)}
                </Link>
              </span>
            ) : (
              <details>
                <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-x-4 gap-y-2">
                  <span>{t(`${key}.waiting`, { count })}</span>
                  <span className={buttonClass('primary')}>{t(`${key}.action`)}</span>
                </summary>
                <ul className="mt-2 border-s-2 border-input ps-4 text-sm">
                  {places.map((p) => (
                    <li key={p.href}>
                      <Link
                        href={p.href}
                        className="inline-flex min-h-11 items-center underline underline-offset-4"
                      >
                        <span>
                          {t.rich(`at.${p.page}`, {
                            company: p.name,
                            count: p.n,
                            name: (c) => <bdi>{c}</bdi>
                          })}
                        </span>
                      </Link>
                    </li>
                  ))}
                  {extra && work.awaiting_companies ? (
                    <li>
                      <Link
                        href="/app/competitors"
                        className="inline-flex min-h-11 items-center underline underline-offset-4"
                      >
                        {t('at.companies', { count: work.awaiting_companies })}
                      </Link>
                    </li>
                  ) : null}
                  {extra && work.awaiting_elsewhere ? (
                    <li className="py-2.5">
                      {t('at.elsewhere', { count: work.awaiting_elsewhere })}
                    </li>
                  ) : null}
                </ul>
              </details>
            )}
          </li>
        )
      })}
    </ul>
  )
}

import { useLocale, useTranslations } from 'next-intl'

import { barOf, placeOf, statusOf, ticksOf, type Dated, type Span } from '@/lib/records/campaigns'
import { formatDay, formatTick } from '@/lib/records/format'
import { cn } from '@/lib/utils'

import { STATUS_LOOK } from './campaign-text'

/**
 * The page's one line is time (ui-contract §4): each campaign from its first
 * to its last day, with today across them. The table below says the same in
 * words, so a screen reader skips this.
 */
export function CampaignTimeline({
  campaigns,
  span,
  today
}: {
  campaigns: ReadonlyArray<Dated & { id: string; name: string }>
  span: Span
  today: string
}) {
  const t = useTranslations('Records.campaigns')
  const locale = useLocale()
  const { days, unit } = ticksOf(span)
  const now = today >= span.from && today <= span.to ? placeOf(today, span) : null
  return (
    <div aria-hidden="true" data-timeline="" className="relative text-sm">
      <div className="relative h-14 text-muted-foreground sm:ms-50">
        {days.map((day, i) => (
          <span
            key={day}
            className={cn(
              'absolute top-0 border-s border-border ps-1.5 whitespace-nowrap',
              i % 2 === 1 && days.length > 4 && 'hidden sm:block'
            )}
            style={{ insetInlineStart: `${placeOf(day, span)}%` }}
          >
            {formatTick(locale, day, unit)}
          </span>
        ))}
        {now !== null ? (
          <span
            className={cn(
              'absolute bottom-0 px-2 font-semibold whitespace-nowrap text-foreground',
              now > 50 && 'end-0'
            )}
            style={now > 50 ? { insetInlineEnd: `${100 - now}%` } : { insetInlineStart: `${now}%` }}
          >
            {t('today', { day: formatDay(locale, today) })}
          </span>
        ) : null}
      </div>
      <ul>
        {campaigns.map((c) => {
          const bar = barOf(c, span)
          const status = statusOf(c, today)
          return (
            <li key={c.id} className="py-2.5 sm:flex sm:items-center">
              <span className="block truncate pe-4 font-semibold sm:w-50 sm:shrink-0">
                <bdi>{c.name}</bdi>
              </span>
              <span className="relative block h-6 flex-1">
                <span
                  className={cn(
                    'absolute inset-y-0 rounded-sm border-2',
                    STATUS_LOOK[status],
                    // It goes on past the end of what is known.
                    c.ends_on === null && 'rounded-e-none border-e-4 border-e-foreground'
                  )}
                  style={{
                    insetInlineStart: `${bar.from}%`,
                    inlineSize: `${bar.size}%`,
                    ...(c.ends_on === null ? { borderInlineEndStyle: 'dotted' } : {})
                  }}
                />
              </span>
            </li>
          )
        })}
      </ul>
      {now !== null ? (
        <div className="pointer-events-none absolute inset-y-0 start-0 end-0 sm:start-50">
          <span
            className="absolute top-8 bottom-0 border-s-2 border-foreground"
            style={{ insetInlineStart: `${now}%` }}
          />
        </div>
      ) : null}
    </div>
  )
}

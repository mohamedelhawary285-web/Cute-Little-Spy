import { useLocale, useTranslations } from 'next-intl'

import { formatNumber } from '@/lib/records/format'
import { placesOf, type Standing } from '@/lib/records/market'
import { cn } from '@/lib/utils'

/** More than this and the names would touch, so the line stands up instead. */
const MOST_ACROSS = 5

/**
 * The dashboard's one line (ui-contract §4): who is cheaper and who is dearer
 * than the average. We are the large solid circle; competitors are outlined.
 * It lies across a wide page and stands on a phone, the dearest at the top.
 */
export function PriceStanding({ standings }: { standings: Standing[] }) {
  const t = useTranslations('Dashboard.index')
  const locale = useLocale()
  const across = standings.length <= MOST_ACROSS
  const { places, average } = placesOf(standings)
  const said = (s: Standing) => formatNumber(locale, String(s.index))
  const named = (s: Standing) =>
    s.isOwn ? t.rich('us', { company: s.name, name: (c) => <bdi>{c}</bdi> }) : <bdi>{s.name}</bdi>

  // Dearest first, with the average in its place and room for the distances.
  const down = [...standings].reverse()
  const rows = down.flatMap((s, i) => {
    const next = down[i + 1]
    const crosses = average !== null && s.index > 100 && (!next || next.index < 100)
    const first = i === 0 && average !== null && s.index < 100
    return [
      ...(first ? [{ mark: true as const, gap: 100 - s.index }] : []),
      { mark: false as const, s, gap: crosses ? s.index - 100 : next ? s.index - next.index : 0 },
      ...(crosses ? [{ mark: true as const, gap: next ? 100 - next.index : 0 }] : [])
    ]
  })

  return (
    <figure aria-label={t('label')} className="text-sm">
      {across ? (
        <div data-standing="across" className="relative hidden h-56 lg:block">
          <span
            aria-hidden="true"
            className="absolute inset-x-0 top-32 -mt-px border-t-2 border-input"
          />
          {average !== null ? (
            <div
              className="absolute top-0 -ms-12 h-44 w-24 text-center"
              style={{ insetInlineStart: `${average}%` }}
            >
              <span className="flex h-20 items-end justify-center pb-1.5">{t('average')}</span>
              <span
                aria-hidden="true"
                className="absolute start-1/2 top-20 h-24 border-s-2 border-foreground"
              />
            </div>
          ) : null}
          <ul>
            {standings.map((s, i) => (
              <li
                key={s.id}
                className="absolute inset-y-0 -ms-12 w-24 text-center"
                style={{ insetInlineStart: `${places[i]}%` }}
              >
                <span
                  className={cn(
                    'absolute inset-x-0 flex justify-center',
                    s.isOwn ? 'top-0 h-18 items-end pb-1.5 font-semibold' : 'top-42'
                  )}
                >
                  <span className="min-w-0 break-words">{named(s)}</span>
                </span>
                <bdi
                  className={cn(
                    'absolute start-1/2 flex items-center justify-center rounded-full border-2 border-foreground',
                    s.isOwn
                      ? 'top-18 -ms-14 size-28 bg-foreground text-2xl font-light text-background'
                      : 'top-25.5 -ms-6.5 size-13 bg-background text-base font-semibold'
                  )}
                >
                  {said(s)}
                </bdi>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div
        data-standing="down"
        className={cn('relative flex min-h-110 flex-col py-6', across && 'lg:hidden')}
      >
        <span
          aria-hidden="true"
          className="absolute inset-y-0 start-12 -ms-px border-s-2 border-input"
        />
        <ul className="relative flex flex-1 flex-col">
          {rows.map((row) => (
            <li
              key={row.mark ? 'average' : row.s.id}
              className="flex items-start gap-8"
              style={{ flexGrow: row.gap }}
            >
              {row.mark ? (
                <>
                  <span aria-hidden="true" className="flex h-8 w-24 items-center justify-center">
                    <span className="w-8 border-t-2 border-foreground" />
                  </span>
                  <span className="flex h-8 items-center text-muted-foreground">
                    {t('average')}
                  </span>
                </>
              ) : (
                <>
                  <span className="flex w-24 shrink-0 justify-center">
                    <bdi
                      className={cn(
                        'flex items-center justify-center rounded-full border-2 border-foreground',
                        row.s.isOwn
                          ? 'size-20 bg-foreground text-xl font-light text-background'
                          : 'size-10 bg-background font-semibold'
                      )}
                    >
                      {said(row.s)}
                    </bdi>
                  </span>
                  <span
                    className={cn(
                      'flex min-w-0 items-center break-words',
                      row.s.isOwn ? 'min-h-20 font-semibold' : 'min-h-10'
                    )}
                  >
                    <span className="min-w-0">{named(row.s)}</span>
                  </span>
                </>
              )}
            </li>
          ))}
        </ul>
      </div>

      <figcaption
        className={cn('justify-between gap-4 text-muted-foreground', across ? 'lg:flex' : 'block')}
      >
        <span className={cn('hidden', across && 'lg:inline')}>{t('cheaper')}</span>
        <span>{t('meaning')}</span>
        <span className={cn('hidden', across && 'lg:inline')}>{t('dearer')}</span>
      </figcaption>
    </figure>
  )
}

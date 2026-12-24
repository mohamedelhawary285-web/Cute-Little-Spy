import { useLocale, useTranslations } from 'next-intl'

import { formatDistance, spread } from '@/lib/records/format'

/** More circles than this would cover each other. */
const MOST = 8

/**
 * The page's one line, from the logo's glasses: how far each branch is from
 * our nearest one (ui-contract §4). The list has the same distances, so a
 * screen reader skips this, and a phone has no room for it.
 */
export function DistanceLine({
  branches
}: {
  branches: ReadonlyArray<{ number: number; metres: number }>
}) {
  const t = useTranslations('Records.branches')
  const locale = useLocale()
  const near = [...branches].sort((a, b) => a.metres - b.metres).slice(0, MOST)
  if (!near.length) return null
  const at = spread(near.map((b) => b.metres))
  return (
    <div className="hidden sm:block">
      <div aria-hidden="true" className="relative h-24">
        <span className="absolute inset-x-0 top-7 border-t-2 border-input" />
        <span className="absolute start-0 top-0 flex size-14 items-center justify-center rounded-full bg-foreground text-sm font-semibold text-background">
          {t('us')}
        </span>
        {near.map((b, i) => (
          <span
            key={b.number}
            className="absolute top-2.5 -ms-10 flex w-20 flex-col items-center gap-2 text-sm"
            style={{ insetInlineStart: `${at[i]}%` }}
          >
            <span className="flex size-9 items-center justify-center rounded-full border-2 border-input bg-background">
              {b.number}
            </span>
            <bdi className="whitespace-nowrap">{formatDistance(locale, b.metres)}</bdi>
          </span>
        ))}
      </div>
      {branches.length > MOST ? (
        <p className="text-xs text-muted-foreground">{t('closestOnly', { count: MOST })}</p>
      ) : null}
    </div>
  )
}

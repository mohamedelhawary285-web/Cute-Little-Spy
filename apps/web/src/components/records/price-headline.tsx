import { useLocale, useTranslations } from 'next-intl'

import { CompetitorForm } from '@/components/records/competitor-form'
import { buttonClass } from '@/components/ui/button'
import { Link } from '@/i18n/navigation'
import { formatMoment, formatMonth } from '@/lib/records/format'
import type { PriceIndex } from '@/lib/records/market'
import { companyHref } from '@/lib/records/types'

const HEADLINE = 'max-w-140 text-xl leading-tight font-light text-balance lg:text-2xl'

/** The dashboard's headline: where our prices stand, or why nobody can say. */
export function PriceHeadline({
  index,
  month,
  timezone,
  country,
  ownId,
  canEdit,
  compared
}: {
  /** Null when it could not be loaded. */
  index: PriceIndex | null | undefined
  month: string
  timezone: string
  country: string
  ownId: string | undefined
  canEdit: boolean
  /** How many competitors are in it, when that is not all of them. */
  compared: number | null
}) {
  const t = useTranslations('Dashboard')
  const page = useTranslations('Records.page')
  const locale = useLocale()

  return index?.state === 'ready' ? (
    <>
      <h1 className={HEADLINE}>
        {index.ours
          ? t(index.ours > 0 ? 'above' : 'below', { pct: Math.abs(index.ours) })
          : t('equal')}
      </h1>
      <p className="mt-2 text-sm text-muted-foreground">
        {index.at
          ? t('from', { count: index.records, time: formatMoment(locale, index.at, timezone) })
          : null}
      </p>
      {index.late ? <p className="text-sm">{t(index.late)}</p> : null}
      {index.skipped ? <p className="text-sm">{t('leftOut', { count: index.skipped })}</p> : null}
      {compared ? (
        <p className="text-sm">
          {t.rich('firstOnly', {
            count: compared,
            link: (c) => (
              <Link href="/app/comparison" className="underline underline-offset-4">
                {c}
              </Link>
            )
          })}
        </p>
      ) : null}
    </>
  ) : index?.state === 'missing' ? (
    <>
      <h1 className={HEADLINE}>
        {t(`missing.${index.what}.title`, {
          month: formatMonth(locale, Date.parse(`${month}T00:00:00Z`))
        })}
      </h1>
      <p className="mt-2 max-w-140">{t(`missing.${index.what}.text`)}</p>
      {index.what === 'ours' && ownId ? (
        <Link href={companyHref(ownId)} className={`${buttonClass('outline')} mt-4`}>
          {t('ourPrices')}
        </Link>
      ) : null}
      {index.what === 'competitors' && canEdit ? (
        <div className="mt-4">
          <CompetitorForm country={country} />
        </div>
      ) : null}
    </>
  ) : (
    <>
      <h1 className={HEADLINE}>{t(index ? 'computing' : 'notLoaded')}</h1>
      <p className="mt-2 max-w-140">{t(index ? 'computingText' : 'notLoadedText')}</p>
      {/* A plain link on purpose: it asks the server for the whole page again. */}
      <a href={`/${locale}/app?period_start=${month}`} className={`${buttonClass('outline')} mt-4`}>
        {page('again')}
      </a>
    </>
  )
}

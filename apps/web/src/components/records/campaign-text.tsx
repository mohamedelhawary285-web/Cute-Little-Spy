import type { Promotion } from '@cute-little-spy/api-client'
import { useLocale, useTranslations } from 'next-intl'

import { statusOf, type Dated, type Status } from '@/lib/records/campaigns'
import { formatDay, formatNumber, formatSpan } from '@/lib/records/format'
import { cn } from '@/lib/utils'

import { Money } from './price-text'

/** The three looks, the same on the time line and on the tags: they differ in shape too. */
export const STATUS_LOOK: Record<Status, string> = {
  running: 'border-primary bg-primary text-primary-foreground',
  upcoming: 'border-dashed border-input',
  ended: 'border-input bg-muted'
}

export function StatusTag({ record, today }: { record: Dated; today: string }) {
  const t = useTranslations('Records.status')
  const status = statusOf(record, today)
  return (
    <span
      className={cn(
        'inline-block rounded-sm border-2 px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap',
        STATUS_LOOK[status]
      )}
    >
      {t(status)}
    </span>
  )
}

/** Both days, or the first one and that no end is known. */
export function Dates({ record, today }: { record: Dated; today: string }) {
  const t = useTranslations('Records.dates')
  const locale = useLocale()
  if (record.ends_on) return <bdi>{formatSpan(locale, record.starts_on, record.ends_on)}</bdi>
  return t(record.starts_on > today ? 'fromOpen' : 'sinceOpen', {
    day: formatDay(locale, record.starts_on)
  })
}

/** What the offer gives: "20% off", "SAR 6.00 off", "Bundle". */
export function Benefit({
  offer
}: {
  offer: Pick<Promotion, 'mechanic' | 'value' | 'value_kind' | 'currency'>
}) {
  const t = useTranslations('Records.offer')
  const locale = useLocale()
  const off =
    offer.value === null
      ? null
      : offer.value_kind === 'percent'
        ? t('percentOff', { value: formatNumber(locale, offer.value) })
        : t.rich('amountOff', {
            money: () => (
              <Money amount={offer.value!} currency={offer.currency!} className="font-normal" />
            )
          })
  if (off && offer.mechanic === 'discount') return off
  return (
    <>
      {t(`mechanics.${offer.mechanic}`)}
      {off ? <>: {off}</> : null}
    </>
  )
}

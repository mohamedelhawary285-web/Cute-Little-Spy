import { useLocale, useTranslations } from 'next-intl'

import { Icon } from '@/components/ui/icon'
import { barFor, changeOf, formatAmount, type Change } from '@/lib/records/format'
import { cn } from '@/lib/utils'

/** An amount with its currency code, never broken across lines. */
export function Money({
  amount,
  currency,
  className
}: {
  amount: string
  currency: string
  className?: string
}) {
  const locale = useLocale()
  return (
    <bdi dir="ltr" className="whitespace-nowrap">
      <span className="text-xs text-muted-foreground">{currency}</span>{' '}
      <span className={cn('font-semibold', className)}>
        {formatAmount(locale, amount, currency)}
      </span>
    </bdi>
  )
}

type Priced = {
  currency: string
  previous: { amount: string; currency: string } | null
  change: string | null
  change_pct: string | null
}

/** What happened since the price before: a word and an arrow, never colour alone. */
export function PriceChange({ price }: { price: Priced }) {
  const t = useTranslations('Records.change')
  const locale = useLocale()
  const change = changeOf(price)
  if (!change) {
    return (
      <span className="text-sm text-muted-foreground">
        {price.previous
          ? t.rich('otherCurrency', {
              price: () => <Money {...price.previous!} className="text-sm" />
            })
          : t('first')}
      </span>
    )
  }
  if (change.direction === 'same') {
    return <span className="text-sm text-muted-foreground">{t('same')}</span>
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-sm whitespace-nowrap">
      <Icon name={change.direction} />
      <span className="font-semibold">
        {t(change.direction)} <bdi>{formatAmount(locale, change.amount, price.currency)}</bdi>
      </span>
      {change.pct ? <bdi className="text-muted-foreground">{change.pct}%</bdi> : null}
    </span>
  )
}

/**
 * The page's one line, from the logo's glasses: the change drawn from "no
 * change" in the middle. Decoration for the words beside it, so it is hidden
 * from screen readers. We are solid; competitors are outlined.
 */
export function ChangeLine({
  change,
  scale,
  isOwn
}: {
  change: Change | null
  scale: number
  isOwn: boolean
}) {
  if (!change?.pct || change.direction === 'same') return null
  const signed = change.direction === 'down' ? `-${change.pct}` : change.pct
  const bar = barFor(signed, scale)
  const end = change.direction === 'down' ? bar.from : bar.to
  return (
    <span aria-hidden="true" className="relative block h-4">
      <span className="absolute inset-x-0 top-2 border-t border-border" />
      <span
        className="absolute top-1.5 h-1 bg-primary"
        style={{ insetInlineStart: `${bar.from}%`, inlineSize: `${bar.to - bar.from}%` }}
      />
      <span className="absolute start-1/2 top-0.5 h-3 border-s border-foreground" />
      <span
        className={cn(
          'absolute top-0 -ms-2 size-4 rounded-full border-2 border-foreground',
          isOwn ? 'bg-foreground' : 'bg-background'
        )}
        style={{ insetInlineStart: `${end}%` }}
      />
    </span>
  )
}

export function StateTag({ state }: { state: string }) {
  const t = useTranslations('Records.state')
  const known = ['draft', 'correction_requested', 'rejected'].includes(state) ? state : 'awaiting'
  return (
    <span className="inline-flex items-center gap-1.5 rounded-sm border border-input px-2 py-1 text-xs font-semibold whitespace-nowrap">
      <Icon name="clock" className="size-3" />
      {t(known)}
    </span>
  )
}

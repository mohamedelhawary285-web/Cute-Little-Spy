'use client'

import { useLocale, useTranslations } from 'next-intl'

import { Icon } from '@/components/ui/icon'
import { savePrice } from '@/lib/records/actions'
import { formatAmount } from '@/lib/records/format'
import { SOURCE_KINDS, type SourceKind } from '@/lib/records/types'

import { Field, FormDialog } from './form-dialog'

/** Offered in the list; the customer's own and the price's own are added. */
const CURRENCIES = ['SAR', 'AED', 'BHD', 'EGP', 'EUR', 'KWD', 'OMR', 'QAR', 'USD']

export type EditablePrice = {
  id: string
  amount: string
  currency: string
  effective_from: string
  source_kind: SourceKind | null
  source_locator: string | null
  approved: boolean
}

/** Adds a price to a product, or changes the one it is given. */
export function PriceForm({
  product,
  today,
  currency,
  lastPrice,
  price,
  look
}: {
  product: { id: string; name: string }
  today: string
  currency: string
  lastPrice?: { amount: string; currency: string } | null
  price?: EditablePrice
  look?: 'primary' | 'outline'
}) {
  const t = useTranslations('Records')
  const locale = useLocale()
  const money = (p: { amount: string; currency: string }) =>
    `${p.currency}\u00a0${formatAmount(locale, p.amount, p.currency)}`
  const used = price?.currency ?? currency
  const fieldError = (name: string, errors: Record<string, string>) =>
    errors[name] ? t(`fieldErrors.${name}.${errors[name]}`) : undefined

  return (
    <FormDialog
      look={price ? 'text' : look}
      trigger={
        price ? (
          <span>
            {t('edit')} <span className="sr-only">{money(price)}</span>
          </span>
        ) : (
          <>
            {look === 'primary' ? <Icon name="plus" /> : null}
            <span>
              {t('price.add')}{' '}
              <span className="sr-only">{t('price.addTo', { product: product.name })}</span>
            </span>
          </>
        )
      }
      title={price ? t('price.editTitle') : t('price.add')}
      subtitle={product.name}
      submit={t('price.save')}
      savedText={(sent) => (sent ? t('price.saved') : t('price.savedNotSent'))}
      action={savePrice}
    >
      {(errors) => (
        <>
          {price ? (
            <input type="hidden" name="id" value={price.id} />
          ) : (
            <input type="hidden" name="product_id" value={product.id} />
          )}
          <div className="grid grid-cols-2 items-start gap-3">
            <Field
              name="amount"
              label={t('price.amount')}
              inputMode="decimal"
              dir="ltr"
              placeholder="0.00"
              defaultValue={price?.amount}
              error={fieldError('amount', errors)}
            />
            <Field
              name="currency"
              label={t('price.currency')}
              defaultValue={used}
              options={[...new Set([used, ...CURRENCIES])].map((c) => ({ value: c, label: c }))}
              error={fieldError('currency', errors)}
            />
          </div>
          <Field
            name="effective_from"
            label={t('price.since')}
            type="date"
            defaultValue={price?.effective_from ?? today}
            error={fieldError('effective_from', errors)}
          />
          <Field
            name="source_kind"
            label={t('price.seen')}
            defaultValue={price?.source_kind ?? ''}
            options={[
              { value: '', label: t('source.none') },
              ...SOURCE_KINDS.map((k) => ({ value: k, label: t(`source.${k}`) }))
            ]}
          />
          <Field
            name="source_locator"
            label={t('price.note')}
            optional
            dir="auto"
            maxLength={500}
            defaultValue={price?.source_locator ?? undefined}
            error={fieldError('source_locator', errors)}
          />
          {price?.approved ? (
            <Field
              name="reason"
              label={t('reason')}
              optional
              maxLength={2000}
              hint={t('approvedEdit')}
              error={fieldError('reason', errors)}
            />
          ) : null}
          {lastPrice ? (
            <p className="text-sm">{t('price.kept', { price: money(lastPrice) })}</p>
          ) : null}
        </>
      )}
    </FormDialog>
  )
}

'use client'

import { useState } from 'react'
import { useTranslations } from 'next-intl'

import { saveOffer } from '@/lib/records/actions'
import {
  CURRENCIES,
  MECHANICS,
  type Choice,
  type Company,
  type Mechanic
} from '@/lib/records/types'

import { DatesFields } from './dates-fields'
import { Field, FormDialog } from './form-dialog'

export type EditableOffer = {
  id: string
  title: string
  mechanic: Mechanic
  value: string | null
  value_kind: 'percent' | 'amount' | null
  currency: string | null
  campaign_id: string | null
  product_id: string | null
  region_id: string | null
  location_id: string | null
  starts_on: string
  ends_on: string | null
  approved: boolean
}

/** What an offer of this company can point to. */
export type OfferSubjects = {
  campaigns: Choice[]
  products: Choice[]
  branches: Choice[]
  regions: Choice[]
}

/** Adds an offer, to a campaign when it is given one, or changes an offer (US2). */
export function PromotionForm({
  company,
  subjects,
  today,
  currency,
  campaign,
  offer
}: {
  company: Company
  subjects: OfferSubjects
  today: string
  currency: string
  /** The campaign the new offer starts in, with its days. */
  campaign?: { id: string; name: string; starts_on: string; ends_on: string | null }
  offer?: EditableOffer
}) {
  const t = useTranslations('Records')
  const [kind, setKind] = useState<string>(offer?.value_kind ?? '')
  const used = offer?.currency ?? currency
  const error = (name: string, errors: Record<string, string>) =>
    errors[name] ? t(`fieldErrors.${name}.${errors[name]}`) : undefined
  // Something it names may not be in the list. It is kept unless it is changed.
  const choices = (none: string, list: Choice[], chosen?: string | null) => [
    { value: '', label: none },
    ...list.map((c) => ({ value: c.id, label: c.name })),
    ...(chosen && !list.some((c) => c.id === chosen)
      ? [{ value: chosen, label: t('offer.notListed') }]
      : [])
  ]
  const area = offer?.region_id
    ? `region:${offer.region_id}`
    : offer?.location_id
      ? `branch:${offer.location_id}`
      : ''
  const areas = [
    ...subjects.regions.map((r) => ({
      id: `region:${r.id}`,
      name: t('offer.inRegion', { name: r.name })
    })),
    ...subjects.branches.map((b) => ({
      id: `branch:${b.id}`,
      name: t('offer.inBranch', { name: b.name })
    }))
  ]

  return (
    <FormDialog
      look={offer || campaign ? 'text' : 'outline'}
      trigger={
        <span>
          {offer ? t('edit') : t('offer.add')}{' '}
          {offer || campaign ? (
            <span className="sr-only">
              {offer ? offer.title : t('offer.addTo', { campaign: campaign!.name })}
            </span>
          ) : null}
        </span>
      }
      title={offer ? t('offer.edit') : t('offer.add')}
      subtitle={campaign?.name ?? company.name}
      submit={t('offer.save')}
      savedText={(sent) => (sent ? t('offer.saved') : t('offer.savedNotSent'))}
      action={saveOffer}
      onOpen={() => setKind(offer?.value_kind ?? '')}
    >
      {(errors) => (
        <>
          {offer ? (
            <input type="hidden" name="id" value={offer.id} />
          ) : (
            <input type="hidden" name="company_id" value={company.id} />
          )}
          <Field
            name="title"
            label={t('offer.title')}
            hint={t('offer.titleHint')}
            dir="auto"
            maxLength={200}
            defaultValue={offer?.title}
            error={error('title', errors)}
          />
          <div className="grid grid-cols-2 items-start gap-3">
            <Field
              name="mechanic"
              label={t('offer.mechanic')}
              defaultValue={offer?.mechanic ?? 'discount'}
              options={MECHANICS.map((m) => ({ value: m, label: t(`offer.mechanics.${m}`) }))}
              error={error('mechanic', errors)}
            />
            <Field
              name="value_kind"
              label={t('offer.saving')}
              defaultValue={offer?.value_kind ?? ''}
              onChange={(e) => setKind(e.target.value)}
              options={(['', 'percent', 'amount'] as const).map((k) => ({
                value: k,
                label: t(`offer.kinds.${k || 'none'}`)
              }))}
            />
            {kind ? (
              <Field
                name="value"
                label={t(kind === 'percent' ? 'offer.percent' : 'offer.amount')}
                inputMode="decimal"
                dir="ltr"
                defaultValue={offer?.value ?? undefined}
                error={error('value', errors)}
              />
            ) : null}
            {kind === 'amount' ? (
              <Field
                name="currency"
                label={t('price.currency')}
                defaultValue={used}
                options={[...new Set([used, ...CURRENCIES])].map((c) => ({ value: c, label: c }))}
                error={error('currency', errors)}
              />
            ) : null}
          </div>
          <Field
            name="product_id"
            label={t('offer.product')}
            defaultValue={offer?.product_id ?? ''}
            options={choices(t('offer.noProduct'), subjects.products, offer?.product_id)}
          />
          <Field
            name="campaign_id"
            label={t('offer.campaign')}
            defaultValue={offer?.campaign_id ?? campaign?.id ?? ''}
            options={choices(t('offer.noCampaign'), subjects.campaigns, offer?.campaign_id)}
          />
          <Field
            name="area"
            label={t('offer.area')}
            defaultValue={area}
            options={choices(t('offer.everywhere'), areas, area)}
          />
          <DatesFields
            from={offer?.starts_on ?? campaign?.starts_on ?? today}
            to={offer ? offer.ends_on : (campaign?.ends_on ?? null)}
            errors={errors}
          />
          {offer?.approved ? (
            <Field
              name="reason"
              label={t('reason')}
              optional
              maxLength={2000}
              hint={t('approvedEdit')}
              error={error('reason', errors)}
            />
          ) : null}
        </>
      )}
    </FormDialog>
  )
}

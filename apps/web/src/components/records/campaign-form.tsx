'use client'

import { useId } from 'react'
import { useTranslations } from 'next-intl'

import { Icon } from '@/components/ui/icon'
import { saveCampaign } from '@/lib/records/actions'
import { CURRENCIES, type Company } from '@/lib/records/types'

import { DatesFields } from './dates-fields'
import { Field, FormDialog } from './form-dialog'

export type EditableCampaign = {
  id: string
  name: string
  channel: string
  objective: string | null
  description: string | null
  starts_on: string
  ends_on: string | null
  spend_estimate: string | null
  currency: string | null
  approved: boolean
}

/** Adds a campaign to a company, or changes the one it is given (US2). */
export function CampaignForm({
  company,
  channels,
  today,
  currency,
  campaign
}: {
  company: Company
  /** The channels in use, offered while typing so that one name is kept. */
  channels: string[]
  today: string
  currency: string
  campaign?: EditableCampaign
}) {
  const t = useTranslations('Records')
  const list = useId()
  const used = campaign?.currency ?? currency
  const error = (name: string, errors: Record<string, string>) =>
    errors[name] ? t(`fieldErrors.${name}.${errors[name]}`) : undefined

  return (
    <FormDialog
      look={campaign ? 'text' : 'primary'}
      trigger={
        campaign ? (
          <span>
            {t('edit')} <span className="sr-only">{campaign.name}</span>
          </span>
        ) : (
          <>
            <Icon name="plus" />
            {t('campaign.add')}
          </>
        )
      }
      title={campaign ? t('campaign.edit') : t('campaign.add')}
      subtitle={company.name}
      submit={t('campaign.save')}
      savedText={(sent) => (sent ? t('campaign.saved') : t('campaign.savedNotSent'))}
      action={saveCampaign}
    >
      {(errors) => (
        <>
          {campaign ? (
            <input type="hidden" name="id" value={campaign.id} />
          ) : (
            <input type="hidden" name="company_id" value={company.id} />
          )}
          <Field
            name="name"
            label={t('campaign.name')}
            dir="auto"
            maxLength={200}
            defaultValue={campaign?.name}
            error={error('name', errors)}
          />
          <Field
            name="channel"
            label={t('campaign.channel')}
            hint={t('campaign.channelHint')}
            dir="auto"
            maxLength={100}
            list={list}
            defaultValue={campaign?.channel}
            error={error('channel', errors)}
          />
          <datalist id={list}>
            {channels.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
          <DatesFields
            from={campaign?.starts_on ?? today}
            to={campaign?.ends_on ?? null}
            errors={errors}
          />
          <div className="grid grid-cols-2 items-start gap-3">
            <Field
              name="spend_estimate"
              label={t('campaign.spend')}
              optional
              inputMode="decimal"
              dir="ltr"
              defaultValue={campaign?.spend_estimate ?? undefined}
              error={error('spend_estimate', errors)}
            />
            <Field
              name="currency"
              label={t('price.currency')}
              defaultValue={used}
              options={[...new Set([used, ...CURRENCIES])].map((c) => ({ value: c, label: c }))}
              error={error('currency', errors)}
            />
          </div>
          <Field
            name="objective"
            label={t('campaign.objective')}
            optional
            dir="auto"
            maxLength={500}
            defaultValue={campaign?.objective ?? undefined}
          />
          <Field
            name="description"
            label={t('campaign.description')}
            optional
            multiline
            maxLength={4000}
            defaultValue={campaign?.description ?? undefined}
          />
          {campaign?.approved ? (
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

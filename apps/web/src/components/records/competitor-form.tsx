'use client'

import { useLocale, useTranslations } from 'next-intl'

import { Icon } from '@/components/ui/icon'
import { saveCompetitor } from '@/lib/records/actions'
import { COUNTRIES } from '@/lib/records/types'

import { Field, FormDialog } from './form-dialog'

/** Adds a competitor to follow. */
export function CompetitorForm({ country }: { country: string }) {
  const t = useTranslations('Records')
  const locale = useLocale()
  const names = new Intl.DisplayNames([locale], { type: 'region' })
  const countries = [...new Set([country, ...COUNTRIES])]
    .map((value) => ({ value, label: names.of(value) ?? value }))
    .sort((a, b) => a.label.localeCompare(b.label, locale))
  const fieldError = (name: string, errors: Record<string, string>) =>
    errors[name] ? t(`fieldErrors.${name}.${errors[name]}`) : undefined

  return (
    <FormDialog
      look="primary"
      trigger={
        <>
          <Icon name="plus" />
          {t('competitor.add')}
        </>
      }
      title={t('competitor.add')}
      submit={t('competitor.save')}
      savedText={(sent) => (sent ? t('competitor.saved') : t('competitor.savedNotSent'))}
      action={saveCompetitor}
    >
      {(errors) => (
        <>
          <Field
            name="name"
            label={t('competitor.name')}
            dir="auto"
            maxLength={500}
            error={fieldError('name', errors)}
          />
          <Field
            name="country"
            label={t('competitor.country')}
            options={countries}
            defaultValue={country}
          />
          <Field
            name="website"
            label={t('competitor.website')}
            optional
            dir="ltr"
            maxLength={2000}
            error={fieldError('website', errors)}
          />
        </>
      )}
    </FormDialog>
  )
}

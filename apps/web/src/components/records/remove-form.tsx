'use client'

import { useTranslations } from 'next-intl'

import { removeRecord } from '@/lib/records/actions'

import { Field, FormDialog } from './form-dialog'

/** Asks before removing a record. An approved one needs a reason. */
export function RemoveForm({
  kind,
  id,
  what,
  approved,
  companyId
}: {
  kind: 'price' | 'product' | 'branch' | 'picture' | 'campaign' | 'offer'
  id: string
  /** The record in words, so the button says what it removes. */
  what: string
  approved: boolean
  /** Where to go once a product or branch is gone: its company's list. */
  companyId?: string
}) {
  const t = useTranslations('Records')
  return (
    <FormDialog
      look="text"
      trigger={
        <span>
          {t('remove')} <span className="sr-only">{what}</span>
        </span>
      }
      title={t(`${kind}.removeTitle`)}
      subtitle={what}
      submit={t(`${kind}.remove`)}
      savedText={null}
      action={removeRecord}
    >
      {(errors) => (
        <>
          <input type="hidden" name="kind" value={kind} />
          <input type="hidden" name="id" value={id} />
          {companyId ? <input type="hidden" name="company_id" value={companyId} /> : null}
          <p className="text-sm">{t(`${kind}.removeText`)}</p>
          {approved ? (
            <Field
              name="reason"
              label={t('removeReason')}
              maxLength={2000}
              error={errors.reason ? t(`fieldErrors.reason.${errors.reason}`) : undefined}
            />
          ) : null}
        </>
      )}
    </FormDialog>
  )
}

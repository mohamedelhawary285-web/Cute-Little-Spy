'use client'

import { useLocale, useTranslations } from 'next-intl'
import { useState } from 'react'

import { formatDay } from '@/lib/records/format'

import { Field } from './form-dialog'

/** The first and last day of a campaign or offer. The last may be unknown. */
export function DatesFields({
  from,
  to,
  errors
}: {
  from: string
  to: string | null
  errors: Record<string, string>
}) {
  const t = useTranslations('Records')
  const locale = useLocale()
  const [start, setStart] = useState(from)
  const [end, setEnd] = useState(to ?? '')
  // Names both days, so it goes as soon as either of them is put right.
  const before = errors.ends_on === 'before' && end && start && end < start
  const problem = before
    ? t('fieldErrors.ends_on.before', {
        end: formatDay(locale, end),
        start: formatDay(locale, start)
      })
    : errors.ends_on && errors.ends_on !== 'before'
      ? t('fieldErrors.ends_on.invalid')
      : undefined
  return (
    <div className="grid grid-cols-2 items-start gap-3">
      <Field
        name="starts_on"
        label={t('dates.start')}
        type="date"
        defaultValue={from}
        onChange={(e) => setStart(e.target.value)}
        error={errors.starts_on ? t('fieldErrors.starts_on.required') : undefined}
      />
      <Field
        name="ends_on"
        label={t('dates.end')}
        type="date"
        defaultValue={to ?? undefined}
        onChange={(e) => setEnd(e.target.value)}
        hint={t('dates.endHint')}
        error={problem}
      />
    </div>
  )
}

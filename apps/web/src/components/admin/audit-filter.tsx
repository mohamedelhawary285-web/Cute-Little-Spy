'use client'

import { useLocale, useTranslations } from 'next-intl'

import { ACCOUNT_LINK, accountButton } from '@/components/account/account-ui'
import { Fields, INPUT, LABEL } from '@/components/account/fields'
import { ProblemAlert } from '@/components/account/problem-alert'
import {
  ACTION_GROUPS,
  actionText,
  FIRST_DAY,
  isFiltered,
  LAST_DAY,
  type AuditFilter
} from '@/lib/admin/audit-text'
import { cn } from '@/lib/utils'

const LINK = cn(ACCOUNT_LINK, 'text-account-sm')
const ERROR = 'audit-period'

/**
 * What happened, and from which day to which. A plain form that asks for this
 * page again, so it needs no script; a client component only because the parts
 * of the account fields are.
 */
export function AuditFilterForm({
  filter,
  file
}: {
  /** What the list shows now. */
  filter: AuditFilter
  /** The address of the download, which has this filter too. */
  file: string
}) {
  const t = useTranslations('Admin.audit')
  const locale = useLocale()
  const page = `/${locale}/app/admin/audit`
  const wrong = filter.problem === 'period'

  const day = (name: 'from' | 'to') => (
    <div className="grid min-w-0 flex-1 basis-40 xl:flex-1">
      <Fields invalid={wrong}>
        <label className={cn(LABEL, 'h-full')}>
          <span className="text-account-xs text-muted-foreground">{t(name)}</span>
          <input
            type="date"
            name={name}
            min={FIRST_DAY}
            max={LAST_DAY}
            defaultValue={filter[name] ?? ''}
            // Where to put it right. The browser does this without a script.
            autoFocus={wrong && name === 'from'}
            aria-invalid={wrong || undefined}
            aria-describedby={wrong ? ERROR : undefined}
            className={INPUT}
          />
        </label>
      </Fields>
    </div>
  )

  return (
    <div className="flex flex-col group-has-[[data-audit=bare]]/audit:hidden">
      {/* Off, so that a browser does not put back a choice that is not applied. */}
      <form action={page} autoComplete="off" className="flex flex-wrap gap-3 xl:flex-nowrap">
        <div className="grid min-w-0 basis-full xl:flex-2">
          <Fields invalid={false}>
            <label className={LABEL}>
              <span className="text-account-xs text-muted-foreground">{t('kind')}</span>
              <select
                name="action"
                defaultValue={filter.action ?? ''}
                className="min-h-7 w-full cursor-pointer bg-ground text-account-base text-foreground outline-none"
              >
                <option value="">{t('everything')}</option>
                {ACTION_GROUPS.map((group) => (
                  <optgroup key={group.key} label={t(`groups.${group.key}`)}>
                    {group.actions.map((action) => (
                      <option key={action} value={action}>
                        {actionText(t, action)}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </label>
          </Fields>
        </div>
        {day('from')}
        {day('to')}
        <button
          type="submit"
          className={accountButton('quiet', 'basis-full xl:shrink-0 xl:basis-auto')}
        >
          {t('show')}
        </button>
      </form>
      {wrong ? (
        <div className="mt-3">
          {/* Read out with the first day, which has the focus. */}
          <ProblemAlert id={ERROR} text={t('period')} quiet />
        </div>
      ) : null}
      {isFiltered(filter) ? (
        <div className="mt-2 flex group-has-[[data-audit=none]]/audit:hidden">
          {/* Plain anchors, as the form: each loads the page from the start. */}
          <a href={page} className={LINK}>
            {t('showEverything')}
          </a>
        </div>
      ) : null}
      <div className="mt-2 hidden group-has-[[data-audit=list]]/audit:flex xl:group-has-[[data-audit=list]]/audit:hidden">
        <a href={file} className={LINK}>
          {t('download')}
        </a>
      </div>
    </div>
  )
}

'use client'

import { useTranslations } from 'next-intl'
import { useId, type SyntheticEvent } from 'react'

import { setPassword } from '@/lib/account/actions'

import { AccountTitle, SmallText } from './account-ui'
import { DeadLink } from './dead-link'
import { Fields, PasswordField } from './fields'
import { ProblemAlert, useProblemText } from './problem-alert'
import { SubmitButton } from './submit-button'
import { useAccountAction } from './use-account-action'

const FIELD_PROBLEMS = new Set(['passwordEmpty', 'short', 'letter', 'digit', 'leaked'])

/**
 * A new password (spec 002 T014; FR-009): the rule is shown first and describes
 * the field, and what saving does to other devices is said before it happens.
 */
export function ResetPasswordForm() {
  const t = useTranslations('Account')
  const ruleId = useId()
  const alertId = useId()
  const { state, pending, run, edited } = useAccountAction()
  const problem = useProblemText(state)
  const invalid = FIELD_PROBLEMS.has(state?.problem ?? '')

  function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault()
    run(setPassword, new FormData(event.currentTarget))
  }

  if (state?.problem === 'link') return <DeadLink type="recovery" />

  return (
    <>
      <div className="flex flex-col gap-2">
        <AccountTitle>{t('choose')}</AccountTitle>
        <p id={ruleId}>{t('rule')}</p>
      </div>
      <form onSubmit={send} noValidate className="flex flex-col gap-4">
        <Fields invalid={invalid}>
          <PasswordField
            label={t('newPassword')}
            autoComplete="new-password"
            invalid={invalid}
            describedBy={invalid ? `${ruleId} ${alertId}` : ruleId}
            onEdit={edited}
          />
        </Fields>
        {problem ? <ProblemAlert id={alertId} text={problem} /> : null}
        <SubmitButton pending={pending} label={t('save')} />
      </form>
      <SmallText>{t('others')}</SmallText>
    </>
  )
}

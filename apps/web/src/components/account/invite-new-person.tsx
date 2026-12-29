'use client'

import { useTranslations } from 'next-intl'
import { useId, useState, type ReactNode, type SyntheticEvent } from 'react'

import type { AccountState } from '@/lib/account/actions'
import { passwordProblem } from '@/lib/account/password-rule'

import { SmallText } from './account-ui'
import { EmailField, Fields, NameField, PasswordField } from './fields'
import { ProblemAlert, useProblemText } from './problem-alert'
import { SubmitButton } from './submit-button'

const EMAIL_PROBLEMS = new Set(['emailEmpty', 'emailOther'])
const PASSWORD_PROBLEMS = new Set(['passwordEmpty', 'short', 'long', 'letter', 'digit', 'leaked'])

/**
 * Joining without an account, on the invitation page and with no second email
 * (D80). The person types the address: the page does not know who holds the link,
 * so it never names the invited one. The rule is shown first; while typing, a red
 * line says what the password still lacks or that the second one differs.
 */
export function NewPerson({
  intro,
  state,
  problem,
  badName,
  pending,
  onSend,
  onEdit
}: {
  intro: ReactNode
  state: AccountState | null
  /** The words for a refusal that is not about the address or the password. */
  problem: string | null
  badName: boolean
  pending: boolean
  onSend: (event: SyntheticEvent<HTMLFormElement>) => void
  onEdit: () => void
}) {
  const t = useTranslations('Account')
  const ruleId = useId()
  const alertId = useId()
  const [typed, setTyped] = useState('')
  const [repeated, setRepeated] = useState('')
  const refused = useProblemText(state)
  // Half of the same password is not a different one yet.
  const differs = repeated !== '' && !typed.startsWith(repeated)
  const missing = useProblemText(
    (typed ? passwordProblem(typed) : null) ?? (differs ? { problem: 'mismatch' } : null)
  )
  const badEmail = EMAIL_PROBLEMS.has(state?.problem ?? '')
  const badPassword = PASSWORD_PROBLEMS.has(state?.problem ?? '')
  const badRepeat = state?.problem === 'mismatch'
  const said = badEmail || badPassword || badRepeat ? refused : problem

  return (
    <>
      {intro}
      <form onSubmit={onSend} noValidate className="flex flex-col gap-4">
        <Fields invalid={badName || badEmail || badPassword || badRepeat}>
          <NameField
            label={t('join.nameLabel')}
            invalid={badName}
            describedBy={badName ? alertId : undefined}
            onEdit={onEdit}
          />
          <EmailField
            invalid={badEmail}
            describedBy={badEmail ? alertId : undefined}
            onEdit={onEdit}
          />
          <PasswordField
            label={t('password')}
            autoComplete="new-password"
            invalid={badPassword}
            describedBy={badPassword || (missing && !said) ? `${ruleId} ${alertId}` : ruleId}
            onEdit={(value) => {
              setTyped(value)
              onEdit()
            }}
          />
          <PasswordField
            label={t('confirmPassword')}
            name="confirm"
            autoComplete="new-password"
            invalid={badRepeat}
            describedBy={badRepeat || (differs && !said) ? alertId : undefined}
            onEdit={(value) => {
              setRepeated(value)
              onEdit()
            }}
          />
        </Fields>
        <p id={ruleId} className="text-start text-account-sm text-muted-foreground">
          {t('rule')}
        </p>
        {said ? (
          <ProblemAlert key="refusal" id={alertId} text={said} red={badPassword || badRepeat} />
        ) : missing ? (
          <ProblemAlert key="missing" id={alertId} text={missing} red quiet />
        ) : null}
        <SubmitButton pending={pending} label={t('join.accept')} working={t('join.joining')} />
      </form>
      <SmallText>{t('join.unexpected')}</SmallText>
    </>
  )
}

'use client'

import { useTranslations } from 'next-intl'
import { useId, useRef, type SyntheticEvent } from 'react'

import { Link } from '@/i18n/navigation'
import { requestLink, signIn, type AccountState } from '@/lib/account/actions'

import { ACCOUNT_LINK, AccountTitle, SmallText } from './account-ui'
import { EmailField, Fields, PasswordField } from './fields'
import { ProblemAlert, useProblemText } from './problem-alert'
import { SentNotice } from './request-link'
import { SubmitButton } from './submit-button'
import { useAccountAction } from './use-account-action'

/**
 * Password sign-in, or an email link instead (spec 002 T014; FR-003, FR-007).
 * A credentials refusal marks BOTH fields: which one was wrong is not known and
 * not said. `unavailable` and `tooMany` mark none, because the password may be
 * right. What was typed survives a refusal (sent by script).
 */
export function SignInForm({ next, invited }: { next?: string; invited?: boolean }) {
  const t = useTranslations('Account')
  const form = useRef<HTMLFormElement>(null)
  const alertId = useId()
  const { state, pending, run, edited } = useAccountAction()
  const problem = useProblemText(state)

  const credentials = state?.problem === 'credentials'
  const badEmail = credentials || state?.problem === 'emailEmpty'
  const badPassword = credentials || state?.problem === 'passwordEmpty'

  function answer(action: (data: FormData) => Promise<AccountState>) {
    if (form.current) run(action, new FormData(form.current))
  }
  function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault()
    answer(signIn)
  }

  if (state?.sent) return <SentNotice email={state.sent} kind="signIn" />

  return (
    <>
      <div className="flex flex-col gap-2">
        <AccountTitle size="signIn">{t('title')}</AccountTitle>
        {next ? <p>{invited ? t('join.comeBack') : t('back')}</p> : null}
      </div>
      <form ref={form} onSubmit={send} noValidate className="flex flex-col gap-4">
        <input type="hidden" name="kind" value="signIn" />
        {next ? <input type="hidden" name="next" value={next} /> : null}
        <Fields invalid={badEmail || badPassword}>
          <EmailField
            invalid={badEmail}
            describedBy={badEmail ? alertId : undefined}
            onEdit={edited}
          />
          <PasswordField
            label={t('password')}
            autoComplete="current-password"
            invalid={badPassword}
            describedBy={badPassword ? alertId : undefined}
            onEdit={edited}
          />
        </Fields>
        {problem ? <ProblemAlert id={alertId} text={problem} /> : null}
        <SubmitButton pending={pending} label={t('signIn')} working={t('working')} />
      </form>
      <div className="flex flex-col">
        <button type="button" onClick={() => answer(requestLink)} className={ACCOUNT_LINK}>
          {t('emailLink')}
        </button>
        <Link href="/forgot-password" className={ACCOUNT_LINK}>
          {t('forgot')}
        </Link>
      </div>
      <SmallText>{t('invited')}</SmallText>
    </>
  )
}

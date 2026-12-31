'use client'

import { useTranslations } from 'next-intl'
import { useId, type SyntheticEvent } from 'react'

import { confirmLink } from '@/lib/account/actions'

import { AccountIntro } from './account-ui'
import { DeadLink } from './dead-link'
import { ProblemAlert, useProblemText } from './problem-alert'
import { SubmitButton } from './submit-button'
import { useAccountAction } from './use-account-action'

/**
 * One button to use an email link (spec 002 T025; R3): opening the page uses
 * nothing up, because an email scanner must not spend the link. The button says
 * "Sign in" for a sign-in link and "Continue" for a password link.
 */
export function ConfirmLink({
  tokenHash,
  type
}: {
  tokenHash: string
  type: 'email' | 'recovery'
}) {
  const t = useTranslations('Account')
  const alertId = useId()
  const { state, pending, run } = useAccountAction()
  const problem = useProblemText(state)

  function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault()
    run(confirmLink, new FormData(event.currentTarget))
  }

  if (!tokenHash || state?.problem === 'link') return <DeadLink type={type} />

  const recovery = type === 'recovery'
  return (
    <>
      <AccountIntro title={recovery ? t('setNew') : t('finish')}>
        <p>{t('confirmText')}</p>
      </AccountIntro>
      <form onSubmit={send} className="flex flex-col gap-4">
        <input type="hidden" name="token_hash" value={tokenHash} />
        <input type="hidden" name="type" value={type} />
        {problem ? <ProblemAlert id={alertId} text={problem} /> : null}
        <SubmitButton
          pending={pending}
          label={recovery ? t('continue') : t('signIn')}
          working={recovery ? undefined : t('working')}
        />
      </form>
    </>
  )
}

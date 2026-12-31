'use client'

import { useLocale, useTranslations } from 'next-intl'
import { useEffect, useId, useRef, type SyntheticEvent } from 'react'

import { requestLink } from '@/lib/account/actions'

import { ACCOUNT_LINK, AccountIntro, SmallText } from './account-ui'
import { EmailField, Fields } from './fields'
import { ProblemAlert, useProblemText } from './problem-alert'
import { SubmitButton } from './submit-button'
import { useAccountAction } from './use-account-action'

type Kind = 'signIn' | 'password'

/** A title that replaced a form takes the focus, so the change is read out. */
function useFocusedTitle() {
  const title = useRef<HTMLHeadingElement>(null)
  useEffect(() => title.current?.focus(), [])
  return title
}

/** "Check your email": the same for every address (FR-008). */
export function SentNotice({ email, kind }: { email: string; kind: Kind }) {
  const t = useTranslations('Account')
  const title = useFocusedTitle()
  const alertId = useId()
  const { state, pending, run } = useAccountAction()
  const problem = useProblemText(state)

  function again(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault()
    run(requestLink, new FormData(event.currentTarget))
  }

  return (
    <>
      <AccountIntro title={t('sent')} titleRef={title}>
        <p>{t.rich('sentText', { address: () => <bdi dir="ltr">{email}</bdi> })}</p>
      </AccountIntro>
      <SmallText>{t('sentHelp')}</SmallText>
      <form onSubmit={again} className="flex flex-col gap-2">
        <input type="hidden" name="kind" value={kind} />
        <input type="hidden" name="email" value={email} />
        {problem ? <ProblemAlert id={alertId} text={problem} /> : null}
        <SubmitButton pending={pending} label={t('sendAgain')} look="quiet" />
        <BackToSignIn />
      </form>
    </>
  )
}

/** A plain anchor: the notice may stand on the sign-in page itself, which must start again. */
function BackToSignIn() {
  const t = useTranslations('Account')
  return (
    <a href={`/${useLocale()}/sign-in`} className={ACCOUNT_LINK}>
      {t('backToSignIn')}
    </a>
  )
}

/** One field and one button that ask for an email link. */
export function RequestLink({
  kind,
  title,
  text,
  replaces = false
}: {
  kind: Kind
  title: string
  text: string
  /** It took the place of another form: a used or old link offers a new one. */
  replaces?: boolean
}) {
  const t = useTranslations('Account')
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (replaces) heading.current?.focus()
  }, [replaces])
  const alertId = useId()
  const { state, pending, run, edited } = useAccountAction()
  const problem = useProblemText(state)
  const invalid = state?.problem === 'emailEmpty'

  function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault()
    run(requestLink, new FormData(event.currentTarget))
  }

  if (state?.sent) return <SentNotice email={state.sent} kind={kind} />

  return (
    <>
      <AccountIntro title={title} titleRef={heading}>
        <p>{text}</p>
      </AccountIntro>
      <form onSubmit={send} noValidate className="flex flex-col gap-4">
        <input type="hidden" name="kind" value={kind} />
        <Fields invalid={invalid}>
          <EmailField
            invalid={invalid}
            describedBy={invalid ? alertId : undefined}
            onEdit={edited}
          />
        </Fields>
        {problem ? <ProblemAlert id={alertId} text={problem} /> : null}
        <SubmitButton pending={pending} label={replaces ? t('another') : t('send')} />
      </form>
      <BackToSignIn />
    </>
  )
}

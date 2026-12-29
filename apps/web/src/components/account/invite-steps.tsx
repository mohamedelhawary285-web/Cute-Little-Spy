'use client'

import { useLocale, useTranslations } from 'next-intl'
import { useEffect, useId, useRef, useState, type ReactNode, type SyntheticEvent } from 'react'

import type { Look } from '@/components/brand/logo-look'
import { Icon } from '@/components/ui/icon'
import { Link } from '@/i18n/navigation'
import { acceptInvitation, keepInvitation, lookAtInvitation } from '@/lib/account/invite'
import { INVITATION_PATH } from '@/lib/account/next-path'

import { AccountLogo } from './account-logo'
import { AccountPage } from './account-page'
import { ACCOUNT_LINK, accountButton, AccountIntro, SmallText } from './account-ui'
import { Fields, NameField } from './fields'
import { NewPerson } from './invite-new-person'
import { ProblemAlert, useProblemText } from './problem-alert'
import { SubmitButton } from './submit-button'
import { useAccountAction } from './use-account-action'

type Step = 'opening' | 'open' | 'ready' | 'new' | 'signIn' | 'name' | 'unusable' | 'noLink'

/** The approved logo of each step looks at what the step is about (T048). */
const AHEAD: Look = [0, 0.9]
const LOOKS: Partial<Record<Step, Look>> = { unusable: [-1, 0.2] }

/**
 * Takes the secret out of the address and hands it to the server (R4). The page
 * may be open already when another link is followed: then only the fragment
 * changes and nothing loads again.
 */
function useInvitationLink(kept: boolean) {
  const [link, setLink] = useState<'opening' | 'kept' | 'none'>('opening')
  const [opened, setOpened] = useState(0)
  const taking = useRef(false)

  useEffect(() => {
    async function take() {
      const token = new URLSearchParams(window.location.hash.slice(1)).get('token')
      if (token === null) {
        // An effect that runs twice finds the address empty the second time.
        if (!taking.current) setLink(kept ? 'kept' : 'none')
        return
      }
      taking.current = true
      setLink('opening')
      // Next follows the address only once its own effects have run, just after
      // this one. Cleaned any earlier, it would write the secret back later.
      await Promise.resolve()
      window.history.replaceState(null, '', window.location.pathname + window.location.search)
      const stored = await keepInvitation(token).catch(() => false)
      taking.current = false
      setLink(stored ? 'kept' : 'none')
      setOpened((count) => count + 1)
    }
    const onChange = () => void take()
    onChange()
    window.addEventListener('hashchange', onChange)
    return () => {
      window.removeEventListener('hashchange', onChange)
    }
    // `kept` is what the page knew when it was drawn; later answers come from here.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  return { link, opened }
}

type Props = {
  /** The browser holds an invitation already. */
  kept: boolean
  /** The address of whoever is signed in. */
  email: string | null
  /** Sign out, but keep the invitation: as a link, and as "Sign out and try again". */
  signOut: ReactNode
  changePerson: ReactNode
}

/** Every state of `/invite/accept` (spec 002 T057; T048 has the designs). */
export function InviteSteps(props: Props) {
  const { link, opened } = useInvitationLink(props.kept)
  // Another link starts again from the first step.
  return <Steps key={opened} link={link} {...props} />
}

function Steps({
  link,
  email,
  signOut,
  changePerson
}: Props & { link: 'opening' | 'kept' | 'none' }) {
  const t = useTranslations('Account')
  const join = useTranslations('Account.join')
  const locale = useLocale()
  const alertId = useId()
  const title = useRef<HTMLHeadingElement>(null)
  const { state, pending, run, edited } = useAccountAction()
  const limited = useProblemText(state)

  const answered = state?.step
  // A title that replaced another one takes the focus, so the change is read out.
  useEffect(() => {
    if (answered) title.current?.focus()
  }, [answered])

  // Signed out, the page asks at once what this person needs: a password of their
  // own, or the account they have. Asking changes nothing.
  const look = link === 'kept' && !email
  useEffect(() => {
    if (look) run(lookAtInvitation, new FormData())
    // Once for each link; the button asks again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [look])

  const step: Step =
    link === 'opening' || (look && !state)
      ? 'opening'
      : (answered ?? (link === 'none' ? 'noLink' : email ? 'ready' : 'open'))
  const badName = state?.problem === 'nameEmpty' || state?.problem === 'nameLong'
  let problem: string | null = null
  if (state?.problem === 'tooMany') problem = limited
  else if (state?.problem === 'nameEmpty') problem = join('nameEmpty')
  else if (state?.problem === 'nameLong') {
    problem = join('nameLong', { length: String(state.length ?? 0) })
  } else if (state?.problem) problem = join(step === 'open' ? 'notOpened' : 'unconfirmed')

  function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault()
    run(acceptInvitation, new FormData(event.currentTarget))
  }
  const alert = problem ? <ProblemAlert id={alertId} text={problem} /> : null
  const accept = (
    <form onSubmit={send} className="flex flex-col gap-4">
      {alert}
      <SubmitButton pending={pending} label={join('accept')} working={join('joining')} />
    </form>
  )
  const who = email ? (
    <div className="flex flex-col">
      <SmallText>{t.rich('signedInAs', { person: () => <bdi dir="ltr">{email}</bdi> })}</SmallText>
      {signOut}
    </div>
  ) : null
  const intro = (heading: string, text: string) => (
    <AccountIntro title={heading} titleRef={title}>
      <p className="text-balance">{text}</p>
    </AccountIntro>
  )

  function body(): ReactNode {
    switch (step) {
      case 'opening':
        return (
          <>
            <p role="status" className="flex items-center justify-center gap-2.5 noscript:hidden">
              <Icon name="busy" className="size-5" />
              {join('opening')}
            </p>
            <div className="hidden noscript:block">
              <AccountIntro title={join('noScript')}>
                <p className="text-balance">{join('noScriptText')}</p>
              </AccountIntro>
            </div>
          </>
        )
      case 'open':
        return (
          <>
            {intro(join('open'), join('openText'))}
            <form
              onSubmit={(event) => {
                event.preventDefault()
                run(lookAtInvitation, new FormData())
              }}
              className="flex flex-col gap-4"
            >
              {alert}
              <SubmitButton pending={pending} label={t('checkAgain')} working={join('opening')} />
            </form>
            <SmallText>{join('unexpected')}</SmallText>
          </>
        )
      case 'ready':
        return (
          <>
            {intro(join('ready'), join('readyText'))}
            {accept}
            {who}
          </>
        )
      case 'new':
        return (
          <NewPerson
            intro={intro(join('open'), join('openText'))}
            state={state}
            problem={problem}
            badName={badName}
            pending={pending}
            onSend={send}
            onEdit={edited}
          />
        )
      case 'signIn':
        return (
          <>
            {intro(join('signIn'), join('signInText'))}
            <Link
              href={{ pathname: '/sign-in', query: { next: `/${locale}${INVITATION_PATH}` } }}
              className={accountButton('primary')}
            >
              {t('signIn')}
            </Link>
          </>
        )
      case 'name':
        return (
          <>
            {intro(join('name'), join('nameText'))}
            <form onSubmit={send} noValidate className="flex flex-col gap-4">
              <Fields invalid={badName}>
                <NameField
                  label={join('nameLabel')}
                  invalid={badName}
                  describedBy={badName ? alertId : undefined}
                  onEdit={edited}
                />
              </Fields>
              {alert}
              <SubmitButton pending={pending} label={join('accept')} working={join('joining')} />
            </form>
            {who}
          </>
        )
      case 'unusable':
        return email ? (
          <>
            {intro(join('unusable'), join('unusableText'))}
            <div className="flex flex-col gap-1">
              <SmallText>
                {t.rich('signedInAs', { person: () => <bdi dir="ltr">{email}</bdi> })}
              </SmallText>
              <SmallText>{join('otherAddress')}</SmallText>
            </div>
            <div className="flex flex-col gap-2">
              {changePerson}
              {/* A plain anchor: `/enter` is a route, and must run each time. */}
              <a href={`/${locale}/enter`} className={ACCOUNT_LINK}>
                {join('openApp')}
              </a>
            </div>
          </>
        ) : (
          <>
            {intro(join('unusable'), join('unusableText'))}
            <div className="flex flex-col gap-3">
              <SmallText>{join('already')}</SmallText>
              <Link href="/sign-in" className={accountButton('quiet')}>
                {t('signIn')}
              </Link>
            </div>
          </>
        )
      case 'noLink':
        return intro(join('noLink'), join('noLinkText'))
    }
  }

  return (
    <AccountPage
      logo={<AccountLogo look={(step !== 'unusable' || email ? LOOKS[step] : null) ?? AHEAD} />}
    >
      {body()}
    </AccountPage>
  )
}

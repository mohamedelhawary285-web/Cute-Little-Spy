import { getTranslations, setRequestLocale } from 'next-intl/server'

import { InviteSteps } from '@/components/account/invite-steps'
import { SignOutForm } from '@/components/account/sign-out-form'
import { signOutToInvitation } from '@/lib/account/actions'
import { getMyEmail } from '@/lib/account/me'
import { readInviteToken } from '@/lib/account/session'

// Depends on who is signed in: never a prerendered copy of somebody else's page.
export const dynamic = 'force-dynamic'

/**
 * Accepting an invitation (spec 002 T057; R4). Opening the page changes nothing:
 * only the button does. It names neither the team nor the invited address,
 * because whoever holds the link may not be the person it was sent to.
 */
export default async function AcceptPage({ params }: PageProps<'/[locale]/invite/accept'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const t = await getTranslations('Account.join')
  const [token, email] = await Promise.all([readInviteToken(), getMyEmail()])

  return (
    <InviteSteps
      // Somebody else is signed in now, or nobody: start again.
      key={email ?? ''}
      kept={token !== null}
      email={email}
      signOut={<SignOutForm action={signOutToInvitation} />}
      changePerson={
        <SignOutForm action={signOutToInvitation} look="button" label={t('changePerson')} />
      }
    />
  )
}

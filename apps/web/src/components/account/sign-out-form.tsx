import { getTranslations } from 'next-intl/server'

import { signOut } from '@/lib/account/actions'

import { ACCOUNT_LINK, accountButton } from './account-ui'
import { BackReload } from './app-guard'

/**
 * "Sign out" for the account pages without app navigation (spec 002 T027). They
 * name teams, so, like the app, one restored by Back loads itself again (R12).
 */
export async function SignOutForm({
  look = 'link',
  action = signOut,
  label
}: {
  look?: 'link' | 'button'
  action?: () => Promise<void>
  label?: string
}) {
  const t = await getTranslations('Account')
  return (
    <form action={action} className="flex flex-col">
      <BackReload />
      <button type="submit" className={look === 'link' ? ACCOUNT_LINK : accountButton('quiet')}>
        {label ?? t('signOut')}
      </button>
    </form>
  )
}

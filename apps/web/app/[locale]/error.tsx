'use client'

import { useTranslations } from 'next-intl'

import { AccountLogo } from '@/components/account/account-logo'
import { AccountPage } from '@/components/account/account-page'
import { accountButton, AccountIntro } from '@/components/account/account-ui'
import { ErrorCode, loadAgain } from '@/components/error-parts'

/** An account page that broke, or the navigation around the signed-in pages. */
export default function LocaleError({ error }: { error: unknown }) {
  const t = useTranslations('Records.page')
  return (
    <AccountPage logo={<AccountLogo />}>
      <div role="alert">
        <AccountIntro title={t('failed')}>
          <p>{t('failedText')}</p>
        </AccountIntro>
      </div>
      <button type="button" onClick={loadAgain} className={accountButton('primary')}>
        {t('again')}
      </button>
      <ErrorCode error={error} />
    </AccountPage>
  )
}

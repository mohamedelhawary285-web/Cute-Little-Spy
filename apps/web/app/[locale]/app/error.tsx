'use client'

import { useTranslations } from 'next-intl'

import { ErrorCode, loadAgain } from '@/components/error-parts'
import { PageMessage } from '@/components/records/page-message'
import { buttonClass } from '@/components/ui/button'

/** A signed-in page that broke. The navigation stays, so the rest is still there. */
export default function AppError({ error }: { error: unknown }) {
  const t = useTranslations('Records.page')
  return (
    <main className="px-4 py-8 lg:px-12 lg:py-10">
      <PageMessage level={1} alert title={t('failed')} text={t('failedText')}>
        <button type="button" onClick={loadAgain} className={buttonClass('primary')}>
          {t('again')}
        </button>
        <ErrorCode error={error} />
      </PageMessage>
    </main>
  )
}

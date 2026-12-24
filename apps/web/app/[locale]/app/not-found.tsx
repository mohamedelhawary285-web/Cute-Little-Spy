import { useTranslations } from 'next-intl'

import { PageMessage } from '@/components/records/page-message'
import { buttonClass } from '@/components/ui/button'
import { Link } from '@/i18n/navigation'

export default function NotFound() {
  const t = useTranslations('Records.page')
  return (
    <main className="px-4 py-8 lg:px-12 lg:py-10">
      <PageMessage level={1} title={t('notFound')} text={t('notFoundText')}>
        <Link href="/app" className={buttonClass('primary')}>
          {t('toDashboard')}
        </Link>
      </PageMessage>
    </main>
  )
}

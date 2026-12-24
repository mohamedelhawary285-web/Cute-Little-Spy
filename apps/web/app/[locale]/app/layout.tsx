import { getTranslations, setRequestLocale } from 'next-intl/server'

import { Logo } from '@/components/brand/logo'
import { Link } from '@/i18n/navigation'

/** The app header, on every signed-in page: the still logo, which leads home. */
export default async function AppLayout({ children, params }: LayoutProps<'/[locale]/app'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const t = await getTranslations({ locale, namespace: 'Shell' })

  return (
    <>
      <header className="flex bg-muted">
        <Link href="/app" aria-label={t('home')} className="block bg-logo-tile px-lg py-sm">
          <Logo name={null} />
        </Link>
      </header>
      {children}
    </>
  )
}

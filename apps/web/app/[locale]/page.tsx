import { getTranslations, setRequestLocale } from 'next-intl/server'

export default async function HomePage({ params }: PageProps<'/[locale]'>) {
  const { locale } = await params
  setRequestLocale(locale)

  const t = await getTranslations('Home')

  return (
    <main className="mx-auto flex min-h-dvh max-w-3xl flex-col gap-6 px-6 py-16">
      <h1 className="text-3xl font-semibold tracking-tight">{t('heading')}</h1>
      <p className="text-base text-muted-foreground">{t('body')}</p>
      <p className="text-sm text-muted-foreground">{t('scaffoldNotice')}</p>
    </main>
  )
}

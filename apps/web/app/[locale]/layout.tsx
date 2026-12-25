import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { hasLocale, NextIntlClientProvider } from 'next-intl'
import { getTranslations, setRequestLocale } from 'next-intl/server'

import { directionFor } from '@/i18n/direction'
import { routing } from '@/i18n/routing'
import { HydrationMarker } from '@/components/hydration-marker'
import { fontVariables } from '@/lib/fonts'

import '@/styles/globals.css'

// The prop types come from `next typegen`, not from a hand-written shape:
// Next.js 16 REMOVED synchronous access to `params`, and the generated types
// are what keep the awaited shape honest.
export function generateStaticParams() {
  return routing.locales.map((locale) => ({ locale }))
}

export async function generateMetadata({ params }: LayoutProps<'/[locale]'>): Promise<Metadata> {
  const { locale } = await params
  const t = await getTranslations({ locale, namespace: 'Metadata' })

  return {
    title: { default: t('title'), template: `%s | ${t('title')}` },
    description: t('description')
  }
}

export default async function LocaleLayout({ children, params }: LayoutProps<'/[locale]'>) {
  const { locale } = await params

  if (!hasLocale(routing.locales, locale)) {
    notFound()
  }

  setRequestLocale(locale)

  return (
    // Dark is the default theme (D47). The stored per-user preference replaces
    // this attribute server-side on first render, in the app shell.
    <html lang={locale} dir={directionFor(locale)} data-theme="dark" className={fontVariables}>
      <body className="min-h-dvh bg-background text-foreground antialiased">
        {/* Runs no markup; it only raises the post-hydration signal the E2E
            suite waits on before it touches `data-theme`. */}
        <HydrationMarker />
        <NextIntlClientProvider>{children}</NextIntlClientProvider>
      </body>
    </html>
  )
}

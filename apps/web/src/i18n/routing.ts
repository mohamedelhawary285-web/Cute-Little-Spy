import { defineRouting } from 'next-intl/routing'

/**
 * The two supported locales. English is the default; Arabic is the RTL locale
 * (constitution Principle IV — bilingual and RTL by default).
 */
export const routing = defineRouting({
  locales: ['en', 'ar'],
  defaultLocale: 'en',
  localePrefix: 'always'
})

export type Locale = (typeof routing.locales)[number]

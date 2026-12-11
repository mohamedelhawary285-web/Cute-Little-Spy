/**
 * Text direction is derived from the locale in one place only, so the layout,
 * the print route and the e-mail templates cannot drift apart.
 */
const RIGHT_TO_LEFT_LOCALES = new Set<string>(['ar'])

export function isRtl(locale: string): boolean {
  return RIGHT_TO_LEFT_LOCALES.has(locale)
}

export function directionFor(locale: string): 'ltr' | 'rtl' {
  return isRtl(locale) ? 'rtl' : 'ltr'
}

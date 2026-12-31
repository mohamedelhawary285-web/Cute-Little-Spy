import { Inter, Noto_Sans_Arabic, Open_Sans } from 'next/font/google'

/**
 * The only place fonts are loaded (spec 015 FR-076). To change a font, change
 * it here and in the font stack of design/tokens.json. Next.js downloads the
 * files when it builds and serves them from our own address, so a visitor's
 * browser never contacts another company.
 *
 * `adjustFontFallback` is off because it would add a resized Arial straight
 * after Open Sans. Arial has Arabic letters, so Arabic would never reach Noto.
 */
const openSans = Open_Sans({
  subsets: ['latin'],
  variable: '--font-open-sans',
  adjustFontFallback: false
})

const notoSansArabic = Noto_Sans_Arabic({
  subsets: ['arabic'],
  variable: '--font-noto-sans-arabic',
  adjustFontFallback: false,
  // The browser fetches it when a page has Arabic letters, so English pages
  // do not wait for a font they do not use.
  preload: false
})

// Inter is additive (spec 002 T012): the account pages' stack puts the Apple
// system font first and Inter second; every other page keeps Open Sans. It is
// not preloaded, so pages that never use it do not wait for it.
const inter = Inter({
  subsets: ['latin'],
  variable: '--font-inter',
  adjustFontFallback: false,
  preload: false
})

export const fontVariables = `${openSans.variable} ${notoSansArabic.variable} ${inter.variable}`

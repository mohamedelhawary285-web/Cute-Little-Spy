'use client'

import type { CSSProperties } from 'react'

import { codeOf, loadAgain } from '@/components/error-parts'
import { buttonClass } from '@/components/ui/button'

import '@/styles/globals.css'

/**
 * The layout that broke also loads the two fonts. Without a value for these, the
 * browser drops the whole font token, with the system font at its end.
 */
const NO_LOADED_FONTS = {
  '--font-open-sans': 'system-ui',
  '--font-noto-sans-arabic': 'system-ui'
} as CSSProperties

/**
 * The last resort: the layout itself broke, and with it the language and the
 * translated texts. So the words are here, and in both languages.
 */
export default function GlobalError({ error }: { error: unknown }) {
  const digest = codeOf(error)
  return (
    <html lang="en" data-theme="dark" style={NO_LOADED_FONTS}>
      <body className="font-sans flex min-h-dvh flex-col items-center justify-center gap-6 bg-background p-6 text-center text-foreground antialiased">
        <title>LCCS</title>
        <main role="alert" className="flex flex-col gap-6">
          <h1 className="text-lg font-semibold">This page did not load</h1>
          <p lang="ar" dir="rtl" className="text-lg font-semibold">
            لم تُحمَّل الصفحة
          </p>
          <button type="button" onClick={loadAgain} className={buttonClass('primary')}>
            Load again · <span lang="ar">أعد التحميل</span>
          </button>
          {digest ? <p className="font-mono text-sm text-muted-foreground">{digest}</p> : null}
        </main>
      </body>
    </html>
  )
}

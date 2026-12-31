'use client'

import { useEffect } from 'react'

/**
 * The app layout's door (spec 002 T031). The layout knows WHO is asking but
 * not WHICH page was asked for, so a visitor who must not see the app is
 * sent onward from here, with the page they opened carried as a safe `next`
 * (sanitised again at sign-in): signed out to sign-in, no usable tenant to
 * `/enter`. Nothing of the app is rendered in that case — the layout returns
 * only this guard, so no tenant data is sent. The address is read from
 * `window` in the effect, so the layout needs no Suspense boundary.
 */
export function AppGuard({ locale, to }: { locale: string; to: 'sign-in' | 'enter' }) {
  useEffect(() => {
    const current = `${window.location.pathname}${window.location.search}`
    const destination =
      to === 'sign-in'
        ? `/${locale}/sign-in?next=${encodeURIComponent(current)}`
        : `/${locale}/enter?next=${encodeURIComponent(current)}`
    window.location.replace(destination)
  }, [locale, to])

  return null
}

/**
 * A page restored by Back (bfcache) is the page as it was — possibly as a
 * signed-in person, after signing out. Reloading it lets the server answer
 * again (spec 002 T031; R12), so no tenant data survives in the restore.
 */
export function BackReload() {
  useEffect(() => {
    const reload = (event: PageTransitionEvent) => {
      if (event.persisted) window.location.reload()
    }
    window.addEventListener('pageshow', reload)
    return () => window.removeEventListener('pageshow', reload)
  }, [])

  return null
}

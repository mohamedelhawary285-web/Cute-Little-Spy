'use client'

import { useSyncExternalStore } from 'react'

const QUERY = '(prefers-reduced-motion: reduce)'

function subscribe(onChange: () => void) {
  // jsdom (the unit tests) and old browsers ship no `matchMedia`; report no
  // preference instead of throwing.
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return () => {}
  }
  const query = window.matchMedia(QUERY)
  query.addEventListener('change', onChange)
  return () => query.removeEventListener('change', onChange)
}

function getSnapshot() {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return false
  }
  return window.matchMedia(QUERY).matches
}

/**
 * The user's `prefers-reduced-motion` setting: true when they asked the
 * system for less motion.
 *
 * SSR-safe by construction, which is the whole reason for the
 * `useSyncExternalStore` shape: React hydrates with the SERVER snapshot
 * (`false`) and only after hydration re-reads the real value, so the server
 * render and the first client render can never differ — no new hydration
 * warning. A `useState(matchMedia(...).matches)` initializer would read
 * `window` during the first client render and diverge from the server HTML.
 *
 * Consumers: `PriceIndexChart` turns its JavaScript bar animation off when
 * this is true (WCAG 2.3.3), and the visual E2E suite emulates the
 * preference so its screenshots are animation-free.
 */
export function useReducedMotion(): boolean {
  return useSyncExternalStore(subscribe, getSnapshot, () => false)
}

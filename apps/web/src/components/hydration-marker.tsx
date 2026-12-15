'use client'

import { useEffect } from 'react'

/**
 * Sets `data-hydrated="true"` on `<html>` once React has taken over the
 * server HTML.
 *
 * A deterministic "this page is interactive" signal for the E2E suite.
 * Playwright's `goto` resolves on the load event, which under `next dev` can
 * be long before hydration finishes; a test that mutates the DOM before that
 * (the visual spec switches `data-theme`) turns every such mutation into a
 * hydration-mismatch warning, and every warning turns the dev overlay into a
 * red "1 Issue" badge that then lands inside the visual screenshots.
 * Effects run only after the hydration commit, so the attribute marks the
 * earliest moment a DOM mutation outside React is safe — an event signal,
 * never a wait for time.
 */
export function HydrationMarker() {
  useEffect(() => {
    document.documentElement.setAttribute('data-hydrated', 'true')
  }, [])

  return null
}

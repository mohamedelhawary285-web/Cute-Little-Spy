import { expect, test, type Page } from '@playwright/test'

const routes = [
  { name: 'dashboard', path: '/app' },
  { name: 'comparison', path: '/app/comparison' }
]

const themes = ['dark', 'light'] as const

/**
 * Settle the page before it is measured or captured, on deterministic
 * signals only — no sleeps, and no raised timeouts:
 *
 * 1. HYDRATION. `goto` resolves on the load event, which under `next dev`
 *    can be long before React finishes hydrating. Mutating the DOM before
 *    that (the `data-theme` switch below) is what produced the real
 *    hydration-mismatch warnings this suite used to log — and every warning
 *    turned the dev overlay into a red "1 Issue" badge that landed inside
 *    the capture at the left edge. The layout's `HydrationMarker` sets
 *    `data-hydrated` in a post-hydration effect, so this wait is
 *    event-driven, and the attribute switch below happens after React owns
 *    the tree — no warning, and the suppressed-and-forgotten kind of fix is
 *    never needed.
 * 2. THE CHART. The price-index chart grows its bars frame by frame from
 *    JavaScript, which Playwright's `animations: 'disabled'` cannot stop
 *    (it only freezes CSS/Web-Animations). That JS grow-in was the flake:
 *    two consecutive mid-animation frames can match each other while
 *    neither matches the baseline. So this suite emulates
 *    `prefers-reduced-motion: reduce` — the chart then renders its bars at
 *    final geometry in one commit (WCAG 2.3.3, honoured in the component,
 *    not a test hack) — and waits for the chart's own `data-chart-ready`
 *    signal, which the component carries as `"false"` while its bars are
 *    still pending and flips to `"true"` once they exist at final geometry.
 *    Because the attribute is present in BOTH states, the locator matches a
 *    pending chart too and the wait below can never be skipped by the chart
 *    not having rendered yet. The dashboard carries no chart, so the
 *    `count()` guard exists for it alone.
 */
async function settleForCapture(page: Page) {
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )

  const chart = page.locator('figure[data-chart-ready]')
  if (await chart.count()) {
    await expect(chart).toHaveAttribute('data-chart-ready', 'true')
  }
}

for (const route of routes) {
  for (const theme of themes) {
    test(`visual ${route.name} ${theme} matches baseline`, async ({ page }, testInfo) => {
      const locale = testInfo.project.name
      // Emulated for the whole page lifetime, before the first navigation.
      // The chart reads the preference through `matchMedia`, so this is what
      // turns its JS bar animation off; the component's own
      // `prefers-reduced-motion` handling then keeps the bars still for a
      // real user who asked for the same thing.
      await page.emulateMedia({ reducedMotion: 'reduce' })
      await page.addInitScript((t) => {
        window.localStorage.setItem('theme', t)
      }, theme)
      await page.goto(`/${locale}${route.path}`)

      await settleForCapture(page)

      // Post-hydration, so the switch cannot race React: the attribute IS
      // the theme switch — no app code reads localStorage, the rendered
      // theme comes from this attribute.
      await page.evaluate((t) => {
        document.documentElement.setAttribute('data-theme', t)
      }, theme)

      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()

      const hasOverflow = await page.evaluate(() => {
        const el = document.documentElement
        return el.scrollWidth - el.clientWidth > 2
      })
      expect(hasOverflow).toBe(false)

      await expect(page).toHaveScreenshot(`${route.name}-${locale}-${theme}.png`, {
        fullPage: true,
        animations: 'disabled',
        maxDiffPixelRatio: 0.02,
        // Headroom, not a retry in disguise. e2e/global-setup.ts removes the
        // cold compile that caused this to flake, but these are FULL-PAGE
        // shots of data-dense pages taken by six workers at once, and this
        // assertion retries against the baseline only until its budget runs
        // out. At the 5s default the worst `en` case measured 6.2s cold and
        // 4.3s warm -- succeeding on nearly its last retry, which is why it
        // failed intermittently rather than consistently. A genuinely wrong
        // screenshot still fails on every retry and reports in the same run,
        // so this buys stability without buying silence.
        timeout: 15_000
      })
    })
  }
}

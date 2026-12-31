import { expect, test, type Page } from '@playwright/test'

const routes: { name: string; path: string; query?: string }[] = [
  { name: 'dashboard', path: '/app' },
  {
    name: 'comparison',
    path: '/app/comparison',
    // The four competitors of the mock: nothing is compared until one is chosen.
    query: [2, 3, 4, 5]
      .map(
        (n) => `&competitor_ids=${'00000000-0000-0000-0000-000000000000'.replaceAll('0', `${n}`)}`
      )
      .join('')
  },
  { name: 'competitors', path: '/app/competitors' },
  {
    name: 'price-changes',
    path: '/app/competitors/price-changes',
    query: '&month=2026-12-01'
  },
  { name: 'products', path: '/app/competitors/22222222-2222-2222-2222-222222222222/products' },
  {
    name: 'product',
    path: '/app/competitors/22222222-2222-2222-2222-222222222222/products/aaaaaaaa-0000-4000-8000-000000000001'
  },
  { name: 'branches', path: '/app/competitors/22222222-2222-2222-2222-222222222222/branches' },
  {
    name: 'campaigns',
    path: '/app/competitors/22222222-2222-2222-2222-222222222222/campaigns',
    query: '&period=all'
  }
]

const themes = ['dark', 'light'] as const

/**
 * T079: dark x light x LTR x RTL on both screens, asserting no clipped,
 * overlapping or untranslated label (SC-008) before the screenshot.
 *
 * Both locales are Playwright projects, so `en` renders LTR and `ar` RTL; the
 * two themes are driven per test below.
 */

/** UI strings that must never survive untranslated on the Arabic screen.
 * Company names, feature ids, periods and currency symbols are data, not UI,
 * so they are deliberately absent. */
const ENGLISH_UI = [
  'Feature matrix',
  'Prices',
  'Price index',
  'Presence',
  'Filters',
  'Competitors',
  'Granularity',
  'Period',
  'Apply',
  'Market comparison',
  'market average',
  'Average 100',
  'What changed',
  'Needs your work',
  'Review them',
  'Latest price change',
  'Campaigns now',
  'No change',
  'Find a competitor',
  'Add competitor',
  'Company',
  'Average',
  'Min',
  'Max',
  'Index',
  'Holds',
  'Does not hold',
  'Not known',
  'We lead',
  'We lag',
  'Level',
  'Select all competitors',
  'First price recorded',
  'No price yet',
  'Add price',
  'Add product',
  'Price history',
  'Store visit',
  'Add branch',
  'Add pictures',
  'Set location',
  'Our branches',
  'Add campaign',
  'Add offer',
  'Running now',
  'Coming up',
  'Ended',
  'no known end',
  'All channels',
  'latest',
  'since'
]

/** A label is clipped when its own box hides its content (overflow hidden or
 * clip with scrollWidth/Height past the box). Scroll containers are not
 * clipping -- the matrix is allowed to scroll horizontally. */
async function assertNoClippedLabels(page: Page) {
  const clipped = await page.evaluate(() => {
    const out: string[] = []
    for (const el of document.querySelectorAll('main *')) {
      const style = getComputedStyle(el)
      if (style.display === 'none' || style.visibility === 'hidden') continue
      if (!el.textContent?.trim()) continue
      // Text for screen readers only is hidden on purpose (Tailwind's sr-only).
      if (el.closest('.sr-only') && style.position !== 'static') continue
      const hides = (axis: 'X' | 'Y') =>
        ['hidden', 'clip'].includes(axis === 'X' ? style.overflowX : style.overflowY)
      const clippedX =
        hides('X') && (el as HTMLElement).scrollWidth > (el as HTMLElement).clientWidth + 1
      const clippedY =
        hides('Y') && (el as HTMLElement).scrollHeight > (el as HTMLElement).clientHeight + 1
      if (clippedX || clippedY) {
        out.push(`${el.tagName.toLowerCase()}: ${el.textContent.trim().slice(0, 40)}`)
      }
    }
    return out
  })
  expect(clipped, `clipped labels: ${clipped.join(' | ')}`).toEqual([])
}

/** Two text boxes overlap when their rectangles intersect by more than a
 * couple of pixels. Ancestor/descendant pairs are excluded: a paragraph
 * containing a span is not an overlap. */
async function assertNoOverlappingLabels(page: Page) {
  const overlaps = await page.evaluate(() => {
    const els = [
      ...document.querySelectorAll(
        'main h1, main h2, main h3, main p, main th, main td, main label, main button, main dt, main dd, main li'
      )
    ].filter((el) => {
      const rect = el.getBoundingClientRect()
      const style = getComputedStyle(el)
      return (
        rect.width > 0 &&
        rect.height > 0 &&
        style.visibility !== 'hidden' &&
        style.display !== 'none' &&
        // False inside a closed list, which has a size but is not drawn.
        el.checkVisibility() &&
        (el.textContent || '').trim()
      )
    })
    const out: string[] = []
    for (let i = 0; i < els.length; i++) {
      for (let j = i + 1; j < els.length; j++) {
        const a = els[i]!
        const b = els[j]!
        if (a.contains(b) || b.contains(a)) continue
        const ra = a.getBoundingClientRect()
        const rb = b.getBoundingClientRect()
        // x/y/width/height, not left/right: those are logical-property
        // lookalikes the lint rule rightly refuses in any file.
        const w = Math.min(ra.x + ra.width, rb.x + rb.width) - Math.max(ra.x, rb.x)
        const h = Math.min(ra.y + ra.height, rb.y + rb.height) - Math.max(ra.y, rb.y)
        if (w > 2 && h > 2) {
          out.push(
            `${a.tagName}:${(a.textContent || '').trim().slice(0, 25)} <> ` +
              `${b.tagName}:${(b.textContent || '').trim().slice(0, 25)}`
          )
        }
      }
    }
    return out.slice(0, 10)
  })
  expect(overlaps, `overlapping labels: ${overlaps.join(' | ')}`).toEqual([])
}

async function assertTranslated(page: Page, locale: string) {
  if (locale !== 'ar') return
  const text = await page.locator('main').innerText()
  for (const english of ENGLISH_UI) {
    expect(text, `untranslated "${english}" on the Arabic screen`).not.toContain(english)
  }
  expect(text, 'the Arabic screen must actually be Arabic').toMatch(/[\u0600-\u06FF]/)
}

/**
 * Settle the page before it is measured or captured, on deterministic
 * signals only -- no sleeps, and no raised timeouts:
 *
 * 1. HYDRATION. `goto` resolves on the load event, which under `next dev`
 *    can be long before React finishes hydrating. Mutating the DOM before
 *    that (the `data-theme` switch below) is what produced the real
 *    hydration-mismatch warnings this suite used to log -- and every warning
 *    turned the dev overlay into a red "1 Issue" badge that landed inside
 *    the capture at the left edge. The layout's `HydrationMarker` sets
 *    `data-hydrated` in a post-hydration effect, so this wait is
 *    event-driven, and the attribute switch below happens after React owns
 *    the tree -- no warning, and the suppressed-and-forgotten kind of fix is
 *    never needed.
 * 2. THE CHART. The price-index chart grows its bars frame by frame from
 *    JavaScript, which Playwright's `animations: 'disabled'` cannot stop
 *    (it only freezes CSS/Web-Animations). That JS grow-in was the flake:
 *    two consecutive mid-animation frames can match each other while
 *    neither matches the baseline. So this suite emulates
 *    `prefers-reduced-motion: reduce` -- the chart then renders its bars at
 *    final geometry in one commit (WCAG 2.3.3, honoured in the component,
 *    not a test hack) -- and waits for the chart's own `data-chart-ready`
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

  const map = page.locator('[data-map]')
  if (await map.count()) await expect(map).toHaveAttribute('data-map', 'drawn')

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
      // Explicit period: the screen defaults to the current month, so without
      // this the baseline's period text (and the select) would change on the
      // first of every month.
      await page.goto(
        `/${locale}${route.path}?granularity=month&period_start=2026-12-01${route.query ?? ''}`
      )

      await settleForCapture(page)

      // Post-hydration, so the switch cannot race React: the attribute IS
      // the theme switch -- no app code reads localStorage, the rendered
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

      // SC-008: the three label failures, checked in all four combinations.
      await assertNoClippedLabels(page)
      await assertNoOverlappingLabels(page)
      await assertTranslated(page, locale)

      await expect(page).toHaveScreenshot(`${route.name}-${locale}-${theme}.png`, {
        fullPage: true,
        animations: 'disabled',
        // The price history is drawn on to today, so its picture changes daily.
        // products.spec.ts checks what it shows.
        // The time line of campaigns and the periods offered move with today too;
        // campaigns.spec.ts checks them.
        // The picture tool shrinks the window for a moment and the map follows,
        // so what it shows is checked in branches.spec.ts.
        mask: [
          page.locator('figure.price-history'),
          page.locator('[data-map]'),
          page.locator('[data-timeline]')
        ],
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

import type { FullConfig } from '@playwright/test'

/**
 * Compile every route the suite screenshots, BEFORE any test runs.
 *
 * `next dev` compiles a route on its first request, and the `webServer`
 * readiness probe only waits for `/en` -- the cheapest route in the app.
 * Measured on this machine, cold versus warm:
 *
 *   /en                   0.20s -> 0.20s   (what the probe waits for)
 *   /en/app               6.45s -> 0.31s
 *   /en/app/comparison    5.27s -> 0.25s
 *
 * Playwright's default `expect` timeout is 5s, and `toHaveScreenshot` retries
 * against the baseline only until that budget runs out. So a worker landing on
 * a cold `/app` spent its whole budget waiting for a compile and failed on a
 * partially-painted frame -- intermittently, since only the FIRST worker to
 * reach each route pays the cost. That is exactly the shape of the flake:
 * `dark` one run, `light` another, never `ar` (the `/en` hit already compiled
 * the shared route tree), and always green when run in isolation.
 *
 * Warming here fixes the cause. Retries would have hidden it: the first
 * attempt would warm the route and the retry would pass, turning a real
 * 6-second cold path into a green run with a retry nobody reads.
 */
/** Per-route ceiling. Generous against a 6.45s cold compile, but finite. */
const WARMUP_TIMEOUT_MS = 60_000

async function globalSetup(config: FullConfig) {
  const baseURL = config.projects[0]?.use?.baseURL ?? 'http://localhost:3100'
  const locales = config.projects.map((p) => p.name).filter(Boolean)
  // The record pages need a company that exists: the mock's, or the seed's.
  const products =
    process.env.E2E_LIVE_API === '1'
      ? ['products', 'branches'].map(
          (tab) => `/app/competitors/${process.env.E2E_COMPETITOR_A_ID}/${tab}`
        )
      : [
          '/app/competitors/22222222-2222-2222-2222-222222222222/products',
          '/app/competitors/22222222-2222-2222-2222-222222222222/products/aaaaaaaa-0000-4000-8000-000000000001',
          '/app/competitors/22222222-2222-2222-2222-222222222222/branches',
          '/app/admin/members',
          '/app/admin/invitations',
          '/app/admin/regions',
          '/app/admin/assignments',
          '/app/admin/audit',
          '/app/admin/audit/download'
        ]
  const paths = [
    '',
    '/app',
    '/app/comparison',
    '/app/competitors',
    '/app/competitors/price-changes',
    ...products
  ]

  const targets = locales.flatMap((locale) => paths.map((p) => `${baseURL}/${locale}${p}`))

  const started = Date.now()
  // Sequential on purpose: concurrent cold compiles contend for the same CPU
  // and were part of why the budget was blown in the first place.
  for (const url of targets) {
    const t0 = Date.now()
    // A deadline covering BOTH the headers and the body. Playwright's
    // `globalTimeout` is 0 (disabled) by default and is not set here, and the
    // `webServer.timeout` values bound server STARTUP, not this function -- so
    // nothing above would stop a stalled warm-up. Without the signal a route
    // that returned headers and then stalled its stream would hang
    // `res.text()` forever, and because every test waits on global setup the
    // whole suite would hang with no failing test to point at. The signal
    // aborts the response itself, so it covers the body, not just the
    // handshake.
    const res = await fetch(url, {
      headers: {
        'cache-control': 'no-cache',
        // The mock's own team is an Analyst's, who may not open every admin page.
        ...(url.includes('/app/admin/') ? { cookie: 'active-tenant=owner-warmup' } : {})
      },
      signal: AbortSignal.timeout(WARMUP_TIMEOUT_MS)
    }).catch((cause: unknown) => {
      throw new Error(
        `warm-up timed out or failed for ${url} after ${Date.now() - t0}ms ` +
          `(limit ${WARMUP_TIMEOUT_MS}ms). A route that never finishes compiling would ` +
          `otherwise hang the whole suite with no failing test to point at.`,
        { cause }
      )
    })
    if (!res.ok) {
      throw new Error(
        `warm-up failed: ${url} answered ${res.status}. Tests would fail later and ` +
          `for a reason that looks nothing like a cold route, so this stops here instead.`
      )
    }
    // Drain the body: a route is not fully compiled until its payload streams.
    // Same deadline applies -- the signal above aborts this read too.
    await res.text()
    const ms = Date.now() - t0
    if (ms > 1_000) console.log(`  warmed ${url} in ${ms}ms`)
  }
  console.log(`warm-up: ${targets.length} routes in ${Date.now() - started}ms`)
}

export default globalSetup

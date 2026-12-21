import { chromium, expect, test } from '@playwright/test'
import { execFile } from 'node:child_process'
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { promisify } from 'node:util'

import { expectDashboardTiles, sessionCookies, type Membership, type Session } from './session'

/**
 * Lighthouse LCP of the authenticated dashboard, on the PRODUCTION build
 * (spec 010 T090: dashboard LCP <= 2.5 s, `frontend.md` §7a).
 *
 * The earlier figure (0.7 s) came from `next dev` behind the E2E bypass, so it
 * said little about a production bundle. Here the session is real: the same
 * sign-in as `signin.spec.ts`, its cookies installed into a Chromium that
 * Playwright launches with a debugging port, and Lighthouse attached to THAT
 * browser (`--port`, `--disable-storage-reset`) so it loads the page signed in.
 *
 * Off by default, because it downloads Lighthouse and takes minutes. Run
 * `pnpm e2e:prod:lcp`. The Lighthouse version is pinned and fetched on demand
 * (not a repository dependency); override with E2E_PROD_LIGHTHOUSE_VERSION.
 *
 * Both Lighthouse form factors are measured, three runs each, and the MEDIAN is
 * asserted: `mobile` is Lighthouse's default (simulated slow 4G, 4x CPU
 * slowdown) and the stricter one; `desktop` is the preset for a desktop viewport.
 */

const API = process.env.E2E_PROD_API_BASE_URL ?? ''
const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL ?? ''
const PUBLISHABLE_KEY = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? ''
const EMAIL = process.env.E2E_PROD_EMAIL ?? 'analyst@acme.example'
const PASSWORD = process.env.E2E_PROD_PASSWORD ?? 'local-dev-password'
const PERIOD = process.env.E2E_PERIOD_START ?? '2026-12-01'
const LIGHTHOUSE = process.env.E2E_PROD_LIGHTHOUSE_VERSION ?? '13.9.1'
const DEBUG_PORT = 9333
const RUNS = 3
const LCP_BUDGET_MS = 2500

test.skip(
  process.env.E2E_PROD_LIGHTHOUSE !== '1' || !API || !SUPABASE_URL || !PUBLISHABLE_KEY,
  'run through `pnpm e2e:prod:lcp`'
)

const run = promisify(execFile)

type Report = {
  runtimeError?: { code: string; message: string }
  finalDisplayedUrl?: string
  categories: { performance: { score: number | null } }
  audits: Record<string, { numericValue?: number; details?: unknown }>
}

type Measurement = {
  lcp: number
  fcp: number
  cls: number
  tbt: number
  score: number
  lcpElement: string
  dom: number
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b)
  return sorted[Math.floor(sorted.length / 2)]!
}

/**
 * What Lighthouse picked as the largest element. Lighthouse 13 dropped the
 * `largest-contentful-paint-element` audit (an earlier version of this spec read
 * it and got an empty label for every run, which made the guard below vacuous);
 * the element now lives in `lcp-breakdown-insight` as a `node` entry.
 */
function lcpElementLabel(report: Report): string {
  const details = report.audits['lcp-breakdown-insight']?.details as
    { items?: Array<{ type?: string; nodeLabel?: string; snippet?: string }> } | undefined
  const node = details?.items?.find((item) => item.type === 'node')
  return `${node?.nodeLabel ?? ''} ${node?.snippet ?? ''}`.trim()
}

function domElements(report: Report): number {
  const details = report.audits['dom-size-insight']?.details as
    { items?: Array<{ statistic?: string; value?: { value?: number } }> } | undefined
  return details?.items?.find((item) => item.statistic === 'Total elements')?.value?.value ?? NaN
}

async function measure(
  url: string,
  preset: 'mobile' | 'desktop',
  file: string
): Promise<Measurement> {
  const args = [
    '--yes',
    `lighthouse@${LIGHTHOUSE}`,
    `"${url}"`,
    `--port=${DEBUG_PORT}`,
    '--only-categories=performance',
    '--output=json',
    `--output-path="${file}"`,
    '--disable-storage-reset',
    '--quiet'
  ]
  if (preset === 'desktop') args.push('--preset=desktop')
  await run('npx', args, { shell: true, timeout: 240_000, maxBuffer: 32 * 1024 * 1024 })

  // E2E_PROD_LCP_KEEP=<dir> keeps the raw reports, for inspecting what was measured.
  const keep = process.env.E2E_PROD_LCP_KEEP
  if (keep) {
    mkdirSync(keep, { recursive: true })
    copyFileSync(file, join(keep, file.split(/[\\/]/).pop()!))
  }
  const report = JSON.parse(readFileSync(file, 'utf8')) as Report
  expect(
    report.runtimeError,
    `lighthouse runtime error: ${report.runtimeError?.message}`
  ).toBeUndefined()
  const lcp = report.audits['largest-contentful-paint']?.numericValue
  expect(lcp, 'lighthouse reported no LCP').toBeDefined()
  return {
    lcp: lcp!,
    fcp: report.audits['first-contentful-paint']?.numericValue ?? NaN,
    cls: report.audits['cumulative-layout-shift']?.numericValue ?? NaN,
    tbt: report.audits['total-blocking-time']?.numericValue ?? NaN,
    score: Math.round((report.categories.performance.score ?? 0) * 100),
    lcpElement: lcpElementLabel(report),
    dom: domElements(report)
  }
}

test('production-build dashboard LCP is within budget, signed in', async ({ request, baseURL }) => {
  test.setTimeout(900_000)

  const signIn = await request.post(`${API}/auth/sign-in`, {
    data: { email: EMAIL, password: PASSWORD }
  })
  expect(signIn.status()).toBe(200)
  const session = (await signIn.json()) as Session
  const me = await request.get(`${API}/me`, {
    headers: { authorization: `Bearer ${session.access_token}` }
  })
  expect(me.status()).toBe(200)
  const memberships = ((await me.json()) as { memberships: Membership[] }).memberships
  const tenant = memberships.find((membership) => membership.tenant_status === 'active')
  expect(tenant, 'the seeded user has an active membership').toBeTruthy()

  const url = `${baseURL}/en/app?granularity=month&period_start=${PERIOD}`
  const dir = mkdtempSync(join(tmpdir(), 'cls-lcp-'))
  const context = await chromium.launchPersistentContext(join(dir, 'profile'), {
    headless: true,
    args: [`--remote-debugging-port=${DEBUG_PORT}`]
  })
  try {
    await context.addCookies([
      ...(await sessionCookies(SUPABASE_URL, PUBLISHABLE_KEY, session)).map((cookie) => ({
        ...cookie,
        url: baseURL!
      })),
      { name: 'active-tenant', value: tenant!.tenant_id, url: baseURL! }
    ])

    // Warm the snapshot, so Lighthouse measures the tiles and not the
    // `computing` skeleton a cold cache answers first.
    const page = context.pages()[0] ?? (await context.newPage())
    await page.goto(url)
    await expect(page.getByText('Sign in to see your dashboard.')).toHaveCount(0)
    await expectDashboardTiles(page)
    // The worker refreshes a stale snapshot; measure the steady state, not the
    // "Recomputing - the figures are the last computed value" banner.
    const stale = page.getByText(/Recomputing/)
    for (let attempt = 0; attempt < 40 && (await stale.count()) > 0; attempt++) {
      await page.waitForTimeout(1_000)
      await page.reload()
    }
    await expect(stale, 'the snapshot never became fresh: is the worker running?').toHaveCount(0)

    const medians: Record<string, number> = {}
    for (const preset of ['mobile', 'desktop'] as const) {
      const runs: Measurement[] = []
      for (let n = 1; n <= RUNS; n++) {
        const measurement = await measure(url, preset, join(dir, `${preset}-${n}.json`))
        // A signed-out render would put its own copy in the LCP slot: refuse it.
        expect(measurement.lcpElement, `${preset} run ${n}: no LCP element reported`).not.toBe('')
        expect(measurement.lcpElement, `${preset} run ${n} measured a signed-out page`).not.toMatch(
          /Sign in to see/
        )
        expect(measurement.lcpElement, `${preset} run ${n} measured a stale page`).not.toMatch(
          /Recomputing/
        )
        expect(
          measurement.dom,
          `${preset} run ${n}: too few DOM nodes for a signed-in dashboard`
        ).toBeGreaterThan(100)
        runs.push(measurement)
        console.log(
          `[lcp] ${preset} run ${n}: LCP ${Math.round(measurement.lcp)} ms, FCP ${Math.round(measurement.fcp)} ms, ` +
            `CLS ${measurement.cls.toFixed(3)}, TBT ${Math.round(measurement.tbt)} ms, score ${measurement.score}, ` +
            `${measurement.dom} DOM nodes, LCP element: ${measurement.lcpElement.slice(0, 90)}`
        )
      }
      medians[preset] = median(runs.map((r) => r.lcp))
      console.log(
        `[lcp] ${preset} MEDIAN LCP ${Math.round(medians[preset]!)} ms ` +
          `(runs: ${runs.map((r) => Math.round(r.lcp)).join(', ')}; budget ${LCP_BUDGET_MS} ms)`
      )
      test.info().annotations.push({
        type: `lcp-${preset}-median-ms`,
        description: String(Math.round(medians[preset]!))
      })
    }

    for (const [preset, value] of Object.entries(medians)) {
      expect(value, `${preset} median LCP`).toBeLessThanOrEqual(LCP_BUDGET_MS)
    }
  } finally {
    await context.close()
    rmSync(dir, { recursive: true, force: true })
  }
})

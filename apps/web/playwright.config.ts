import { defineConfig, devices } from '@playwright/test'

// A DEDICATED port, not 3000. The suite signs itself in with
// `E2E_AUTH_BYPASS`, which only the server Playwright starts receives, so a
// developer's own server on 3000 would answer every request signed OUT and the
// signed-in assertions would fail for a reason that looks nothing like the
// cause. A separate port means that server is never reached by accident.
const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? 'http://localhost:3100'
// Derived, never hard-coded a second time: the readiness probe below uses
// `baseURL`, so a `PLAYWRIGHT_BASE_URL` on another port would have started Next
// on 3100 and then waited for a server that was never going to appear there --
// the suite would time out before running a single test.
const basePort = new URL(baseURL).port || '3100'

// Live mode points the app at a REAL API instead of the deterministic mock:
// `E2E_LIVE_API=1` plus `E2E_ACCESS_TOKEN`/`E2E_TENANT_ID` from a live harness.
// The mock is skipped there, because the whole point is that no fake answers.
// Default stays mock-only so the committed suite is self-contained in CI.
const live = process.env.E2E_LIVE_API === '1'
const mockUrl = 'http://127.0.0.1:4010'
const apiBaseUrl = live ? (process.env.E2E_API_BASE_URL ?? 'http://127.0.0.1:8000') : mockUrl

export default defineConfig({
  testDir: './e2e',
  // Compiles /app and /app/comparison before any test runs. Without it a
  // worker landing on a cold route spends the whole 5s expect budget waiting
  // for `next dev` to compile (measured: 6.45s cold, 0.31s warm) and the
  // screenshot assertion fails on a partly-painted frame. See
  // e2e/global-setup.ts for the measurements and why a retry was wrong here.
  globalSetup: './e2e/global-setup.ts',
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 2 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  use: {
    baseURL,
    trace: 'on-first-retry'
  },
  // The suite runs against the DEVELOPMENT server, and that is forced by the
  // security guard on the bypass rather than chosen for convenience.
  //
  // `getServerApiContext` honours `E2E_AUTH_BYPASS` only when NODE_ENV is not
  // `production`, because that function is the verified-identity source for
  // every server component and an env-var-only guard would mean one stray
  // variable in a deployed environment granted full cross-tenant access with
  // no sign-in. `next start` forces NODE_ENV=production and ignores an
  // override -- measured, not assumed: under `pnpm start` with NODE_ENV=test
  // the dashboard still rendered its signed-out state and no mock figure. So a
  // production server cannot sign these tests in, by design.
  //
  // The trade: these runs no longer exercise the production build, so a defect
  // that appears only under production bundling or minification would be
  // missed here. That is a smaller risk than a bypass a deployment could
  // enable, and `pnpm build` still runs as its own gate.
  //
  // `reuseExistingServer` is FALSE for the app server even outside CI: a
  // reused server was started by somebody else and never received the `env`
  // below, so it would answer signed-out and fail the suite misleadingly.
  webServer: [
    ...(live
      ? []
      : [
          {
            command: 'node ./e2e/mock-api.mjs',
            url: `${mockUrl}/healthz`,
            reuseExistingServer: !process.env.CI,
            timeout: 30_000
          }
        ]),
    {
      command: `pnpm exec next dev -p ${basePort}`,
      url: `${baseURL}/en`,
      reuseExistingServer: false,
      timeout: 180_000,
      env: {
        ...process.env,
        API_BASE_URL: apiBaseUrl,
        E2E_AUTH_BYPASS: '1',
        // Where pictures and the street map come from. The mock serves both; a
        // live run signs pictures at the local storage service.
        NEXT_PUBLIC_SUPABASE_URL: live ? 'http://127.0.0.1:54321' : mockUrl,
        NEXT_PUBLIC_MAP_TILES_URL: live ? '' : `${mockUrl}/riyadh.pmtiles`,
        E2E_TENANT_ID: process.env.E2E_TENANT_ID ?? '00000000-0000-0000-0000-000000000001'
      }
    }
  ],
  // Every story runs in both locales: English left-to-right and Arabic
  // right-to-left (constitution Principle IV).
  projects: [
    { name: 'en', use: { ...devices['Desktop Chrome'], locale: 'en-GB' } },
    { name: 'ar', use: { ...devices['Desktop Chrome'], locale: 'ar-SA' } }
  ]
})

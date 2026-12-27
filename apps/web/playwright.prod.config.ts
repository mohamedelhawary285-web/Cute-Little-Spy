import { defineConfig, devices } from '@playwright/test'

// The PRODUCTION-build suite (spec 010 T090). Run it with `pnpm e2e:prod` from
// the repository root: `scripts/prod_signin_e2e.mjs` starts the API, builds the
// app and passes the local Supabase settings in.
//
// Unlike `playwright.config.ts`, this one serves `next start`, so the E2E
// bypass in `src/lib/auth/server.ts` cannot run (NODE_ENV is `production`), and
// `E2E_AUTH_BYPASS` is stripped from the server's environment as well. Every
// signed-in assertion here therefore rests on a real Supabase session.
const port = 3200
const baseURL = `http://localhost:${port}`

const serverEnv: Record<string, string> = {}
for (const [name, value] of Object.entries(process.env)) {
  if (value !== undefined && name !== 'E2E_AUTH_BYPASS' && name !== 'E2E_ACCESS_TOKEN') {
    serverEnv[name] = value
  }
}

export default defineConfig({
  testDir: './e2e-prod',
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: 'list',
  use: { baseURL, trace: 'retain-on-failure' },
  webServer: {
    command: `pnpm exec next start -p ${port}`,
    url: `${baseURL}/en`,
    // Never reuse: a server somebody else started may carry the bypass.
    reuseExistingServer: false,
    timeout: 120_000,
    env: serverEnv
  },
  projects: [
    { name: 'en', use: { ...devices['Desktop Chrome'], locale: 'en-GB' } },
    {
      name: 'ar',
      // These open `/en` pages only; a second run would measure the same thing.
      testIgnore: ['**/lcp.spec.ts', '**/pages.spec.ts', '**/signin.spec.ts'],
      use: { ...devices['Desktop Chrome'], locale: 'ar-SA' }
    }
  ]
})

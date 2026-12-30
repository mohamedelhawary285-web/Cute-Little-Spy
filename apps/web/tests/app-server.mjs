/**
 * Starts the app for the e2e tests (e2e.config.ts), as playwright.config.ts
 * does for its own: the stand-in API (e2e/mock-api.mjs, port 4010) with made-up
 * data, and `next dev` with the sign-in that only a development server accepts.
 * It never reads a .env file and never reaches a real API.
 *
 * Not beside a Playwright run or another `next dev` of this app: they share the
 * API's port and the build folder.
 */
import { spawn } from 'node:child_process'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'

const port = process.argv[2] ?? '3200'
const api = 'http://127.0.0.1:4010'

await import('../e2e/mock-api.mjs')

const next = spawn(
  process.execPath,
  [createRequire(import.meta.url).resolve('next/dist/bin/next'), 'dev', '-p', port],
  {
    cwd: fileURLToPath(new URL('..', import.meta.url)),
    stdio: 'inherit',
    env: {
      ...process.env,
      API_BASE_URL: api,
      E2E_AUTH_BYPASS: '1',
      E2E_TENANT_ID: '00000000-0000-0000-0000-000000000001',
      NEXT_PUBLIC_SUPABASE_URL: api,
      NEXT_PUBLIC_MAP_TILES_URL: `${api}/riyadh.pmtiles`
    }
  }
)
next.on('exit', (code) => process.exit(code ?? 1))
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => next.kill())
process.on('exit', () => next.kill())

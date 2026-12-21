#!/usr/bin/env node
/**
 * `pnpm e2e:prod` -- real sign-in against the PRODUCTION build (spec 010 T090).
 *
 * `pnpm e2e` runs `next dev` with `E2E_AUTH_BYPASS`, and `pnpm e2e:live` uses a
 * token that `live_api_server.py` minted and installed itself. Neither proves the
 * path a deployment takes. This run does, with nothing injected:
 *
 *   1. The API starts the way it ships (`uvicorn api.main:create_app --factory`)
 *      with only `SUPABASE_URL` and the publishable key. It fetches the project
 *      JWKS at startup (A29, `current_user.ensure_jwks`); the harness never calls
 *      `set_jwks`. `/readyz` must answer 200, which it does only once that key
 *      set is non-empty.
 *   2. `apps/web` is built with `next build` and served with `next start`, where
 *      the E2E bypass cannot run (it is guarded by NODE_ENV, which `next start`
 *      forces to `production`). `E2E_AUTH_BYPASS` is removed from every child.
 *   3. `apps/web/e2e-prod/signin.spec.ts` signs a seeded user in through the
 *      API's `POST /auth/sign-in` (the product path: throttled, real GoTrue),
 *      installs the returned session as `@supabase/ssr` cookies -- what the
 *      not-yet-built sign-in page will do with `setSession` -- and loads the
 *      dashboard, which forwards the token to the API.
 *
 * LOCAL ONLY. The Supabase URL must be a loopback address; a hosted project is
 * refused, because load and sign-in tests against hosted environments need
 * their own approval.
 *
 * Preconditions (checked): `pnpm db:start`, then `pnpm db:verify` (seed +
 * `api_user`). Overrides: E2E_PROD_API_BASE_URL (default http://127.0.0.1:8000),
 * E2E_PROD_EMAIL / E2E_PROD_PASSWORD (default the seed's analyst@acme.example),
 * E2E_PERIOD_START, E2E_PROD_SKIP_BUILD=1 (reuse an existing `.next` build that
 * was built with the same Supabase URL). Extra CLI arguments go to Playwright.
 *
 * `--lcp` (`pnpm e2e:prod:lcp`) runs ONLY `e2e-prod/lcp.spec.ts`: the Lighthouse
 * LCP of the signed-in dashboard on this same production build (T090). It is
 * off by default because it fetches Lighthouse and takes minutes. It also starts
 * the analysis worker (`uv run --package worker worker`, local database only),
 * because without it a stale snapshot is never refreshed and the dashboard would
 * be measured showing its "Recomputing" banner instead of its steady state.
 */

import { execFileSync, spawn } from 'node:child_process'
import { createServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const API_BASE = process.env.E2E_PROD_API_BASE_URL ?? 'http://127.0.0.1:8000'
const apiUrl = new URL(API_BASE)
const API_HOST = apiUrl.hostname
const API_PORT = Number(apiUrl.port || 80)
const WEB_PORT = 3200
const LOOPBACK = new Set(['127.0.0.1', 'localhost', '::1', '[::1]'])

const LCP = process.argv.includes('--lcp')
const passthrough = process.argv.slice(2).filter((arg) => arg !== '--lcp')

const log = (message) => console.log(`[prod] ${message}`)
const delay = (ms) => new Promise((done) => setTimeout(done, ms))
const shell = process.platform === 'win32'

/** The environment every child gets: the parent's, minus the bypass. */
function childEnv(extra) {
  const env = { ...process.env, ...extra }
  delete env.E2E_AUTH_BYPASS
  delete env.E2E_ACCESS_TOKEN
  delete env.E2E_LIVE_API
  if (LCP) env.E2E_PROD_LIGHTHOUSE = '1'
  return env
}

function portIsFree(host, port) {
  return new Promise((done) => {
    const probe = createServer()
    probe.once('error', (error) => done(error.code !== 'EADDRINUSE'))
    probe.once('listening', () => probe.close(() => done(true)))
    probe.listen(port, host)
  })
}

function killTree(pid) {
  if (!pid) return
  try {
    if (process.platform === 'win32') {
      execFileSync('taskkill', ['/PID', String(pid), '/T', '/F'], { stdio: 'ignore' })
    } else {
      process.kill(-pid, 'SIGTERM')
    }
  } catch {
    // Already gone: the harness must not mask the run's own exit code.
  }
}

/** The local stack's URL and publishable key, from the env or `supabase status`. */
function supabaseConfig() {
  let url = process.env.SUPABASE_URL
  let key = process.env.SUPABASE_PUBLISHABLE_KEY ?? process.env.SUPABASE_ANON_KEY
  if (!url || !key) {
    const raw = execFileSync('npx', ['--no-install', 'supabase', 'status', '-o', 'json'], {
      cwd: ROOT,
      shell,
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'ignore']
    })
    const status = JSON.parse(raw.slice(raw.indexOf('{')))
    url ??= status.API_URL
    key ??= status.PUBLISHABLE_KEY ?? status.ANON_KEY
  }
  if (!url || !key) throw new Error('no Supabase URL/publishable key: is `pnpm db:start` running?')
  const host = new URL(url).hostname
  if (!LOOPBACK.has(host)) {
    throw new Error(
      `refusing ${host}: this run is local only. A hosted project needs its own approval.`
    )
  }
  return { url, key }
}

function run(command, args, env, label) {
  return new Promise((done) => {
    const child = spawn(command, args, { cwd: ROOT, env, stdio: 'inherit', shell })
    child.on('exit', (code) => done(code ?? 1))
    child.on('error', (error) => {
      console.error(`[prod] could not start ${label}: ${error.message}`)
      done(1)
    })
  })
}

async function waitForReady(deadlineMs) {
  const deadline = Date.now() + deadlineMs
  let last = 'no response'
  while (Date.now() < deadline) {
    try {
      const response = await fetch(`${API_BASE}/readyz`, { signal: AbortSignal.timeout(3_000) })
      if (response.ok) return
      last = `HTTP ${response.status}`
    } catch (error) {
      last = error.message
    }
    await delay(500)
  }
  throw new Error(
    `${API_BASE}/readyz never answered 200 (last: ${last}). 503 means the database or the ` +
      'startup JWKS fetch is not ready -- check SUPABASE_URL and that the stack is up.'
  )
}

async function main() {
  for (const [host, port] of [
    [API_HOST, API_PORT],
    ['127.0.0.1', WEB_PORT]
  ]) {
    if (!(await portIsFree(host, port))) {
      throw new Error(`${host}:${port} is in use; this run must own its API and web servers`)
    }
  }

  const supabase = supabaseConfig()
  const dbUrl = process.env.SUPABASE_DB_URL
  if (LCP && dbUrl && !LOOPBACK.has(new URL(dbUrl).hostname)) {
    throw new Error('refusing SUPABASE_DB_URL: the worker for this run must use the local database')
  }
  log(`local Supabase ${supabase.url}; API ${API_BASE}; web http://localhost:${WEB_PORT}`)

  const api = spawn(
    'uv',
    [
      'run', '--project', 'apps/api', 'uvicorn', 'api.main:create_app', '--factory',
      '--host', API_HOST, '--port', String(API_PORT)
    ],
    {
      cwd: ROOT,
      env: childEnv({
        SUPABASE_URL: supabase.url,
        SUPABASE_PUBLISHABLE_KEY: supabase.key
      }),
      detached: process.platform !== 'win32',
      stdio: ['ignore', 'inherit', 'inherit'],
      shell
    }
  )
  // The worker is only for `--lcp`; it connects to the local database (its default
  // DSN) and refuses to start against anything else.
  const worker = LCP
    ? spawn('uv', ['run', '--project', 'apps/worker', 'worker'], {
        cwd: ROOT,
        env: childEnv({}),
        detached: process.platform !== 'win32',
        stdio: ['ignore', 'inherit', 'inherit'],
        shell
      })
    : null
  const stopApi = () => {
    killTree(api.pid)
    killTree(worker?.pid)
  }
  process.once('SIGINT', () => {
    stopApi()
    process.exit(130)
  })
  process.once('SIGTERM', () => {
    stopApi()
    process.exit(143)
  })

  const webEnv = childEnv({
    NEXT_PUBLIC_SUPABASE_URL: supabase.url,
    NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: supabase.key,
    API_BASE_URL: API_BASE,
    E2E_PROD_API_BASE_URL: API_BASE
  })

  let exitCode = 1
  try {
    await waitForReady(90_000)
    log('API ready: /readyz 200, so the startup JWKS fetch succeeded')

    if (process.env.E2E_PROD_SKIP_BUILD === '1') {
      log('reusing the existing production build (E2E_PROD_SKIP_BUILD=1)')
    } else {
      log('building apps/web for production (NEXT_PUBLIC_* are inlined at build time)')
      const built = await run('pnpm', ['--filter', '@cute-little-spy/web', 'build'], webEnv, 'next build')
      if (built !== 0) throw new Error(`next build exited ${built}`)
    }

    exitCode = await run(
      'pnpm',
      [
        '--filter', '@cute-little-spy/web', 'exec', 'playwright', 'test',
        '--config', 'playwright.prod.config.ts',
        ...(LCP ? ['e2e-prod/lcp.spec.ts'] : []),
        ...passthrough
      ],
      webEnv,
      'Playwright'
    )
  } finally {
    stopApi()
  }
  process.exit(exitCode)
}

main().catch((error) => {
  console.error(`[prod] ${error.message}`)
  process.exit(1)
})

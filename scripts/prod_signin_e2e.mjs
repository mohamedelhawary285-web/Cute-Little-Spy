#!/usr/bin/env node
/**
 * `pnpm e2e:prod` -- real sign-in against the PRODUCTION build (spec 010 T090).
 *
 * `pnpm e2e` runs `next dev` with `E2E_AUTH_BYPASS`, and `pnpm e2e:live` uses a
 * token that `live_api_server.py` minted and installed itself. Neither proves the
 * path a deployment takes. This run does, with nothing injected:
 *
 *   1. The API starts the way it ships (`uvicorn api.main:create_app --factory`)
 *      with only `SUPABASE_URL` and the local stack's own keys. It fetches the project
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
 *   4. A loopback stand-in accepts Resend's `POST /emails` (spec 002 T011), so
 *      invitation and ownership emails can be read back without a real key.
 *      Supabase's own emails do NOT arrive there: the local stack sends them
 *      through Resend (`supabase/config.toml`), so tests make their links in the
 *      database (`e2e-prod/people.ts`). Both inbox addresses are passed on as
 *      `E2E_PROD_MAIL_INBOX_URL` and `E2E_PROD_RESEND_INBOX_URL`.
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
 *
 * `--agent` (`pnpm e2e:prod:agent`) runs `apps/web/tests-prod` instead of
 * Playwright: an AI agent that uses the pages as a person does. It needs the
 * Claude Code login of this computer and costs a little, so CI does not run it.
 */

import { execFileSync, spawn } from 'node:child_process'
import { randomBytes, randomUUID } from 'node:crypto'
import { createServer as createHttpServer } from 'node:http'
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
const AGENT = process.argv.includes('--agent')
const passthrough = process.argv.slice(2).filter((arg) => arg !== '--lcp' && arg !== '--agent')

const log = (message) => console.log(`[prod] ${message}`)
const delay = (ms) => new Promise((done) => setTimeout(done, ms))
const shell = process.platform === 'win32'

/** The environment every child gets: the parent's, minus the bypass. */
function childEnv(extra) {
  const env = { ...process.env, ...extra }
  delete env.E2E_AUTH_BYPASS
  delete env.E2E_ACCESS_TOKEN
  delete env.E2E_LIVE_API
  if (!extra.SUPABASE_SERVICE_ROLE_KEY) delete env.SUPABASE_SERVICE_ROLE_KEY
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

/**
 * A loopback stand-in for Resend (spec 002 T011, R8). `api/mail.py` posts to
 * `MAIL_API_URL` with `Authorization: Bearer <RESEND_API_KEY>` and Resend's
 * `/emails` JSON shape. The stand-in keeps every accepted message in memory and
 * serves them back from `/api/v1/messages` and `/api/v1/message/{ID}` in
 * Mailpit's shape, so production-build
 * tests can read invitation and ownership emails with one inbox helper for both
 * Supabase's Mailpit and this stand-in. `E2E_PROD_MAIL_INBOX_URL` and
 * `E2E_PROD_RESEND_INBOX_URL` are both base URLs.
 *
 * Bound to 127.0.0.1 on an ephemeral port; nothing leaves this machine.
 */
function createMailStandIn(apiKey) {
  const messages = []
  const server = createHttpServer(async (req, res) => {
    const path = new URL(req.url ?? '/', 'http://127.0.0.1').pathname
    const json = (status, body) => {
      res.writeHead(status, { 'content-type': 'application/json' })
      res.end(JSON.stringify(body))
    }
    const isInbox = path === '/api/v1/messages' || path === '/messages'
    if (isInbox && req.method === 'GET') {
      json(200, { messages, total: messages.length, count: messages.length })
      return
    }
    if (isInbox && req.method === 'DELETE') {
      messages.length = 0
      json(200, { messages: [], total: 0, count: 0 })
      return
    }
    if (path.startsWith('/api/v1/message/') && req.method === 'GET') {
      const found = messages.find((message) => message.ID === path.split('/').pop())
      json(found ? 200 : 404, found ?? { message: 'Not found' })
      return
    }
    if (path !== '/emails' || req.method !== 'POST') {
      json(404, { message: 'Not found' })
      return
    }
    if (req.headers.authorization !== `Bearer ${apiKey}`) {
      json(401, { message: 'Invalid API key' })
      return
    }
    const chunks = []
    for await (const chunk of req) {
      chunks.push(chunk)
      if (Buffer.concat(chunks).length > 1_000_000) {
        json(413, { message: 'Too large' })
        return
      }
    }
    let body
    try {
      body = JSON.parse(Buffer.concat(chunks).toString('utf8'))
    } catch {
      json(400, { message: 'Invalid JSON' })
      return
    }
    const id = randomUUID()
    const createdAt = new Date().toISOString()
    const addresses = (value) =>
      (Array.isArray(value) ? value : [value])
        .filter(Boolean)
        .map((entry) => {
          const [, name, address] = /^(.*?)\s*<([^<>]+)>$/.exec(entry) ?? [, '', entry]
          return { Name: name, Address: address }
        })
    messages.push({
      id,
      created_at: createdAt,
      ...body,
      ID: id,
      Created: createdAt,
      From: addresses(body.from)[0] ?? { Name: '', Address: '' },
      To: addresses(body.to),
      Subject: body.subject ?? '',
      Text: body.text ?? '',
      HTML: body.html ?? ''
    })
    json(200, { id })
  })

  return new Promise((done, fail) => {
    server.once('error', fail)
    server.listen(0, '127.0.0.1', () => {
      const port = server.address().port
      done({
        url: `http://127.0.0.1:${port}/emails`,
        inboxUrl: `http://127.0.0.1:${port}`,
        stop: () => new Promise((resolveStop) => server.close(resolveStop))
      })
    })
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
  let mailpitUrl = process.env.E2E_PROD_MAIL_INBOX_URL
  // Creates the account of an invited person (spec 002 R5). For the API process only.
  let serviceKey = process.env.SUPABASE_SERVICE_ROLE_KEY
  if (!url || !key || !serviceKey) {
    const raw = execFileSync('npx', ['--no-install', 'supabase', 'status', '-o', 'json'], {
      cwd: ROOT,
      shell,
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'ignore']
    })
    const status = JSON.parse(raw.slice(raw.indexOf('{')))
    url ??= status.API_URL
    key ??= status.PUBLISHABLE_KEY ?? status.ANON_KEY
    mailpitUrl ??= status.MAILPIT_URL
    serviceKey ||= status.SERVICE_ROLE_KEY
  }
  if (!url || !key) throw new Error('no Supabase URL/publishable key: is `pnpm db:start` running?')
  const host = new URL(url).hostname
  if (!LOOPBACK.has(host)) {
    throw new Error(
      `refusing ${host}: this run is local only. A hosted project needs its own approval.`
    )
  }
  if (mailpitUrl && !LOOPBACK.has(new URL(mailpitUrl).hostname)) {
    throw new Error(`refusing Mailpit ${mailpitUrl}: not a loopback address`)
  }
  return { url, key, serviceKey, mailpitUrl }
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
  // Per-run values, never checked in: the proxy secret and the stand-in's API
  // key are shared only by the children of this one process.
  const proxySecret = randomBytes(24).toString('hex')
  const resendKey = `re_${randomBytes(16).toString('hex')}`
  const clientAddressHeader = 'X-Edge-Client-Ip'
  const mail = await createMailStandIn(resendKey)
  log(
    `local Supabase ${supabase.url}; API ${API_BASE}; ` +
      `web http://localhost:${WEB_PORT}; mail stand-in ${mail.url}`
  )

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
        SUPABASE_PUBLISHABLE_KEY: supabase.key,
        SUPABASE_SERVICE_ROLE_KEY: supabase.serviceKey,
        WEB_PROXY_SECRET: proxySecret,
        RESEND_API_KEY: resendKey,
        MAIL_FROM: 'Cute Little Spy <noreply@acme.example>',
        MAIL_API_URL: mail.url,
        WEB_BASE_URL: `http://localhost:${WEB_PORT}`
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
    E2E_PROD_API_BASE_URL: API_BASE,
    // Local stand-in for the deployment's edge: the web reads only this header,
    // which tests set per browser context to give each visitor their own quota.
    WEB_PROXY_SECRET: proxySecret,
    CLIENT_ADDRESS_HEADER: clientAddressHeader,
    // Our Resend stand-in's inbox. Supabase's own emails reach neither (see above).
    E2E_PROD_MAIL_INBOX_URL: supabase.mailpitUrl ?? 'http://127.0.0.1:54324',
    E2E_PROD_RESEND_INBOX_URL: mail.inboxUrl,
    E2E_PROD_MAIL_API_URL: mail.url,
    E2E_PROD_CLIENT_ADDRESS_HEADER: clientAddressHeader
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
        '--filter', '@cute-little-spy/web', 'exec',
        ...(AGENT
          ? ['e2e', 'run', '--config', 'e2e.prod.config.ts']
          : ['playwright', 'test', '--config', 'playwright.prod.config.ts']),
        ...(LCP ? ['e2e-prod/lcp.spec.ts'] : []),
        ...passthrough
      ],
      AGENT ? { ...webEnv, E2E_TELEMETRY_DISABLED: '1' } : webEnv,
      AGENT ? 'the AI agent' : 'Playwright'
    )
  } finally {
    stopApi()
    await mail.stop()
  }
  process.exit(exitCode)
}

main().catch((error) => {
  console.error(`[prod] ${error.message}`)
  process.exit(1)
})

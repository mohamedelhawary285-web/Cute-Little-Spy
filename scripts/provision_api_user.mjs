// scripts/provision_api_user.mjs
//
// Re-provisions the `api_user` connection role on the LOCAL Supabase stack.
//
// Why this exists: `supabase db reset` recreates the cluster's roles, so a
// role created by hand does not survive it. The API's pytest gate connects as
// `api_user` — the role that holds NO privilege until a request runs
// `set local role authenticated` (FR-052, D18) — so after a reset every test
// fails with `password authentication failed for user "api_user"` until the
// role is created again. `pnpm run db:verify` runs `db reset`, so the gate
// order documented in CLAUDE.md (`db:verify` then the pytest gate) was
// broken by construction.
//
// The role's SHAPE is defined once, in `supabase/scripts/create_api_user.sql`,
// and this script only RUNS that file. It does not restate the shape: the
// four negatives (noinherit, member of `authenticated` and nothing else, no
// BYPASSRLS, no superuser) live in one file and are asserted by pgTAP
// `015_connection_role.sql`.
//
// The PASSWORD is supplied at runtime and never enters the change history. It
// is read from the DSN the API and its tests already use — `SUPABASE_API_DB_URL`
// when set, otherwise the default in `apps/api/src/api/db.py` — so the value
// is named in exactly one place per path and this script adds no second copy.
//
// Usage:
//   node scripts/provision_api_user.mjs
//   pnpm run db:provision

import {readFile} from 'node:fs/promises'
import {dirname, join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {spawn} from 'node:child_process'

const repoRoot = join(dirname(fileURLToPath(import.meta.url)), '..')
const sqlPath = join(repoRoot, 'supabase', 'scripts', 'create_api_user.sql')
const configPath = join(repoRoot, 'supabase', 'config.toml')
const dbPyPath = join(repoRoot, 'apps', 'api', 'src', 'api', 'db.py')

function fail(message) {
  console.error(`error: ${message}`)
  process.exit(1)
}

// ---------------------------------------------------------------------------
// The local container. The CLI names it `supabase_db_<project_id>`, and the
// project id is in supabase/config.toml — read from there rather than
// hardcoded, so a renamed project does not silently break the provisioning.
// ---------------------------------------------------------------------------

async function localContainer() {
  const config = await readFile(configPath, 'utf8')
  const match = config.match(/^\s*project_id\s*=\s*"([^"]+)"/m)
  if (!match) fail(`supabase/config.toml has no project_id`)
  return `supabase_db_${match[1]}`
}

// ---------------------------------------------------------------------------
// The password. From SUPABASE_API_DB_URL when set, else from the default DSN
// in apps/api/src/api/db.py — the same value the API and the pytest gate
// will connect with, so the role and the clients always agree.
// ---------------------------------------------------------------------------

async function apiUserPassword() {
  let dsn = process.env.SUPABASE_API_DB_URL
  if (!dsn) {
    const source = await readFile(dbPyPath, 'utf8')
    const match = source.match(/^DEFAULT_DSN\s*=\s*"([^"]+)"/m)
    if (!match) fail(
      'no password source: set SUPABASE_API_DB_URL, or add a DEFAULT_DSN to apps/api/src/api/db.py',
    )
    dsn = match[1]
  }
  let url
  try {
    url = new URL(dsn)
  } catch {
    // The DSN itself is NOT echoed: it carries the password.
    fail('could not parse the DSN as a URL — check SUPABASE_API_DB_URL')
  }
  const password = decodeURIComponent(url.password)
  if (!password) {
    fail('the DSN carries no password: api_user cannot be provisioned without one')
  }
  // The password is used VERBATIM. Silently editing it would provision a role
  // whose password is not the one the API connects with, and the failure would
  // surface later as an authentication error with nothing to explain it. A
  // value psql's `-v name=value` cannot carry is refused here instead.
  if (/[\r\n]/.test(password)) {
    fail('the password contains a newline, which psql cannot pass as a variable')
  }
  return password
}

// ---------------------------------------------------------------------------
// Run the SQL in the local container's psql.
// ---------------------------------------------------------------------------

function runPsql(container, sql, password) {
  return new Promise((resolve, reject) => {
    const child = spawn(
      'docker',
      [
        'exec',
        '-i',
        container,
        'psql',
        '-U',
        'postgres',
        '-d',
        'postgres',
        // ON_ERROR_STOP is set HERE, at the invocation, rather than relying on
        // the `\set` inside the SQL file: psql's default is to CONTINUE after
        // a SQL error and exit 0, so a failed statement would be reported as
        // a successful provisioning. The file sets it too; this makes the
        // guarantee independent of the file's own first executable line.
        '-v',
        'ON_ERROR_STOP=1',
        '-v',
        `api_user_password=${password}`,
      ],
      {stdio: ['pipe', 'inherit', 'inherit']},
    )
    child.on('error', reject)
    child.on('close', (code) => {
      if (code === 0) resolve()
      else reject(new Error(`psql exited with code ${code}`))
    })
    child.stdin.end(sql)
  })
}

const container = await localContainer()
const password = await apiUserPassword()
const sql = await readFile(sqlPath, 'utf8')

try {
  await runPsql(container, sql, password)
} catch (error) {
  fail(
    `could not provision api_user in ${container}: ${error.message}\n` +
      'Is the local stack running? (`pnpm run db:start`)',
  )
}

console.log(`api_user provisioned in ${container}`)

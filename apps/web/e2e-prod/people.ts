import { execFileSync } from 'node:child_process'
import { createHash, randomBytes } from 'node:crypto'

import type { BrowserContext } from '@playwright/test'

/**
 * People and email links for `account.spec.ts` (spec 002 T016), written into
 * the LOCAL database: `scripts/prod_signin_e2e.mjs` refuses a hosted project.
 *
 * Links are made here because the local Supabase sends its emails to Resend and
 * not to the test inbox. GoTrue treats them exactly like the ones it emails,
 * and only this way can a link be more than an hour old.
 */
const DATABASE = process.env.E2E_PROD_DB_CONTAINER ?? 'supabase_db_cute-little-spy'

/** Runs one script; `:'name'` in it is a quoted value, never pasted text. */
export function sql(script: string, values: Record<string, string> = {}): string {
  const set = Object.entries(values).flatMap(([name, value]) => ['-v', `${name}=${value}`])
  return execFileSync(
    'docker',
    ['exec', '-i', DATABASE, 'psql', '-U', 'postgres', '-qAt', '-v', 'ON_ERROR_STOP=1', ...set],
    { input: script, encoding: 'utf8' }
  ).trim()
}

/** The seed's password; `person` gives it to the people it makes. */
export const PASSWORD = 'local-dev-password'

/**
 * A person of this spec's own, with the seed's password again on every run.
 * They are kept: the audit log refers to whoever has signed in.
 */
export function person(email: string, tenant?: 'acme'): string {
  sql(
    `insert into auth.users (id, instance_id, aud, role, email, encrypted_password,
                             email_confirmed_at, created_at, updated_at,
                             raw_app_meta_data, raw_user_meta_data,
                             confirmation_token, recovery_token, email_change,
                             email_change_token_new, email_change_token_current,
                             phone_change, phone_change_token, reauthentication_token)
     select gen_random_uuid(), '00000000-0000-0000-0000-000000000000', 'authenticated',
            'authenticated', :'email', s.encrypted_password, now(), now(), now(),
            '{"provider":"email","providers":["email"]}', '{"full_name":"Test Person"}',
            '', '', '', '', '', '', '', ''
       from auth.users s
      where s.email = 'analyst@acme.example'
        and not exists (select 1 from auth.users where email = :'email');
     update auth.users u set encrypted_password = s.encrypted_password
       from auth.users s where s.email = 'analyst@acme.example' and u.email = :'email';
     delete from auth.sessions
      where user_id = (select id from auth.users where email = :'email');
     insert into public.memberships (tenant_id, user_id, role)
     select t.id, u.id, 'viewer' from public.tenants t, auth.users u
      where t.slug = :'tenant' and u.email = :'email'
     on conflict (tenant_id, user_id) do nothing;`,
    { email, tenant: tenant ?? '' }
  )
  return email
}

/** Takes this spec's people out of the seeded tenant again. */
export function removeMemberships(locale: string, domain = 'account.example'): void {
  // One language only: the other may still be running.
  sql(
    `delete from public.memberships
      where user_id in (select id from auth.users where email like '%-' || :'locale' || '@' || :'domain');`,
    { locale, domain }
  )
}

/** An email link as GoTrue stores it. Only the newest of a person works. */
export function link(email: string, minutesAgo = 0): string {
  const hash = randomBytes(28).toString('hex')
  sql(
    `begin;
     delete from auth.one_time_tokens
      where user_id = (select id from auth.users where email = :'email');
     insert into auth.one_time_tokens (id, user_id, token_type, token_hash, relates_to)
     select gen_random_uuid(), id, 'recovery_token', :'hash', email
       from auth.users where email = :'email';
     update auth.users
        set recovery_token = :'hash',
            recovery_sent_at = now() - make_interval(mins => :'ago'::int)
      where email = :'email';
     commit;`,
    { email, hash, ago: String(minutesAgo) }
  )
  return hash
}

export function sessionCount(email: string): number {
  return Number(
    sql(
      `select count(*) from auth.sessions s join auth.users u on u.id = s.user_id
        where u.email = :'email';`,
      { email }
    )
  )
}

const digest = (value: string) => createHash('sha256').update(value).digest('hex')

/** Makes a browser a visitor of its own, so no test uses up another's tries. */
export async function newVisitor(context: BrowserContext): Promise<string> {
  const part = () => randomBytes(2).toString('hex')
  // The API counts the address in its normal form.
  const visitor = new URL(`http://[2001:db8::${part()}:${part()}]`).hostname.slice(1, -1)
  await context.setExtraHTTPHeaders({
    [process.env.E2E_PROD_CLIENT_ADDRESS_HEADER!]: visitor
  })
  return visitor
}

/** As if this address had used up its ten tries in this hour (spec 001 FR-021). */
export function spendTries(email: string): void {
  sql(
    `insert into public.auth_throttle
            (scope, key_hash, window_start, failure_count, last_failure_at)
     values ('email', decode(:'key', 'hex'), date_trunc('hour', now()), 10, now())
     on conflict (scope, key_hash, window_start) do update set failure_count = 10;`,
    { key: digest(email) }
  )
}

/** Gives back the tries of the addresses and visitors a test used. */
export function forgetTries(emails: string[], visitors: string[]): void {
  const keys = [...emails.map(digest), ...visitors.map((v) => digest(`origin:${v}`))]
  if (!keys.length) return
  sql(
    `delete from public.auth_throttle
      where encode(key_hash, 'hex') = any(string_to_array(:'keys', ','));
     delete from public.auth_throttle_pairs
      where encode(origin_hash, 'hex') = any(string_to_array(:'keys', ','));`,
    { keys: keys.join(',') }
  )
}

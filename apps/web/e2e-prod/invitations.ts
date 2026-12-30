import { createHash, randomBytes } from 'node:crypto'

import { person, sql } from './people'

/**
 * Invitations for `join.spec.ts` (spec 002 T051), written into the LOCAL
 * database. The API makes the same rows and emails the link; that is checked in
 * `apps/api/tests/integration/test_invitations_workflow.py`.
 */
const hashOf = (token: string) => createHash('sha256').update(token).digest('hex')

/** The team of one language's run, made anew: nothing of an earlier run counts. */
export function freshTeam(locale: string, slug = `join-${locale}`): string {
  const name = `Join Co ${locale.toUpperCase()}`
  sql(
    `delete from public.tenants where slug = :'slug';
     insert into public.tenants (name, slug, country, base_currency, default_locale, status)
     values (:'name', :'slug', 'SA', 'SAR', :'locale', 'active');`,
    { locale, name, slug }
  )
  return name
}
export const teamId = (locale: string) =>
  sql(`select id from public.tenants where slug = 'join-' || :'locale';`, { locale })

export function removeTeam(locale: string, slug = `join-${locale}`): void {
  sql(`delete from public.tenants where slug = :'slug';`, { slug })
}

/** Whether a password email was ever asked for: joining needs only the invitation. */
export const passwordEmails = (email: string) =>
  sql(`select count(recovery_sent_at) from auth.users where email = :'email';`, { email })

/** An address that no run has used. */
export const newAddress = (locale: string) =>
  `new-${randomBytes(4).toString('hex')}-${locale}@join.example`

/** Somebody with an account they have signed in to, and in Acme already. */
export function established(name: string, locale: string): string {
  const email = person(`${name}-${locale}@join.example`, 'acme')
  sql(`update auth.users set last_sign_in_at = now() where email = :'email';`, { email })
  return email
}
export function leaveAcme(locale: string): void {
  sql(
    `delete from public.memberships
      where user_id in (select id from auth.users where email like '%-' || :'locale' || '@join.example');`,
    { locale }
  )
}

/** Invites an address to this run's team; an open invitation is replaced. */
export function invitation(email: string, locale: string, slug = `join-${locale}`): string {
  const token = randomBytes(32).toString('base64url')
  sql(
    `begin;
     update public.invitations i set revoked_at = now()
       from public.tenants t
      where t.id = i.tenant_id and t.slug = :'slug' and i.email = :'email'
        and i.accepted_at is null and i.revoked_at is null;
     insert into public.invitations (tenant_id, email, role, token_hash, expires_at, locale)
     select id, :'email', 'viewer', decode(:'hash', 'hex'), now() + interval '1 day', :'locale'
       from public.tenants where slug = :'slug';
     update public.invitations old set superseded_by = new.id
       from public.invitations new
      where new.token_hash = decode(:'hash', 'hex') and old.tenant_id = new.tenant_id
        and old.email = new.email and old.id <> new.id and old.accepted_at is null
        and old.superseded_by is null;
     commit;`,
    { email, locale, slug, hash: hashOf(token) }
  )
  return token
}

/** Everything that opening a link could have changed, as one line. */
export function traces(token: string): string {
  return sql(
    `select concat_ws('|', i.accepted_at is not null, i.updated_at,
              (select count(*) from auth.users u where u.email = i.email),
              (select count(*) from public.audit_log l where l.entity_id = i.id))
       from public.invitations i where i.token_hash = decode(:'hash', 'hex');`,
    { hash: hashOf(token) }
  )
}

/** The role in this run's team and the saved name, or an empty line. */
export function joined(email: string, locale: string): string {
  return sql(
    `select concat_ws('|', m.role, p.full_name)
       from public.memberships m
       join public.tenants t on t.id = m.tenant_id and t.slug = 'join-' || :'locale'
       join auth.users u on u.id = m.user_id and u.email = :'email'
       join public.profiles p on p.user_id = u.id;`,
    { email, locale }
  )
}

/** As if this visitor had tried twenty links that do not work (FR-030). */
export function spendLinkTries(visitor: string): void {
  sql(
    `insert into public.auth_throttle
            (scope, key_hash, window_start, failure_count, last_failure_at)
     values ('invite_origin', decode(:'key', 'hex'), date_trunc('hour', now()), 20, now())
     on conflict (scope, key_hash, window_start) do update set failure_count = 20;`,
    { key: hashOf(`origin:${visitor}`) }
  )
}

import { randomBytes } from 'node:crypto'

import type { Browser } from '@e2e-dev/web'
import type { App, Screen } from 'e2e'

import { freshTeam, removeTeam } from '../e2e-prod/invitations'
import { forgetTries, PASSWORD, person, sql } from '../e2e-prod/people'

/**
 * A team of one test's own, its people and its emails. Everything is written into
 * the LOCAL database; the emails are read from the runner's stand-in for Resend.
 */
export type Team = { slug: string; name: string; people: string[] }
type Role = 'owner' | 'admin' | 'analyst' | 'viewer' | 'field_supervisor'

export function makeTeam(): Team {
  const slug = `walk-${randomBytes(4).toString('hex')}`
  return { slug, name: freshTeam('en', slug), people: [] }
}

export function removeTeamOf(team: Team): void {
  removeTeam('en', team.slug)
  // The browser sends no visitor address here, so the API counts this computer.
  forgetTries(team.people, ['127.0.0.1'])
}

/** Somebody with an account, a name and a role in the team. */
export function member(team: Team, role: Role, name: string): string {
  const email = person(`${role.replace('_', '-')}-${team.slug}@walk.example`)
  sql(
    `insert into public.memberships (tenant_id, user_id, role)
     select t.id, u.id, :'role'::app.member_role from public.tenants t, auth.users u
      where t.slug = :'slug' and u.email = :'email';
     update public.profiles set full_name = :'name'
      where user_id = (select id from auth.users where email = :'email');`,
    { slug: team.slug, email, role, name }
  )
  team.people.push(email)
  return email
}

export function region(team: Team, nameEn: string, nameAr: string): void {
  sql(
    `insert into public.regions (tenant_id, name_en, name_ar, country)
     select id, :'en', :'ar', 'SA' from public.tenants where slug = :'slug';`,
    { slug: team.slug, en: nameEn, ar: nameAr }
  )
}

export const roleOf = (team: Team, email: string) =>
  sql(
    `select m.role from public.memberships m
       join public.tenants t on t.id = m.tenant_id and t.slug = :'slug'
       join auth.users u on u.id = m.user_id and u.email = :'email';`,
    { slug: team.slug, email }
  )

type Mail = { To: Array<{ Address: string }>; Subject: string; HTML: string; Text: string }

/** The emails our API sent to this address, oldest first. */
export async function mailsTo(address: string): Promise<Mail[]> {
  const inbox = process.env.E2E_PROD_RESEND_INBOX_URL
  if (!inbox) throw new Error('no inbox: run through `pnpm e2e:prod:agent`')
  const answer = await fetch(`${inbox}/api/v1/messages`)
  if (!answer.ok) throw new Error(`the inbox answered ${answer.status}`)
  const { messages } = (await answer.json()) as { messages: Mail[] }
  return messages.filter((mail) => mail.To.some((to) => to.Address === address))
}

/** The invitation link in an email, as a path of the app. */
export function linkIn(mail: Mail | undefined): string {
  const link = /https?:\/\/[^\s"<]+(\/(?:en|ar)\/invite\/accept#token=[\w-]+)/.exec(
    mail?.Text ?? ''
  )
  if (!link) throw new Error('the email holds no invitation link')
  return link[1]!
}

/** Signs in on the real page, as somebody who was not here before. */
export async function signIn(
  { app, browser, screen }: { app: App; browser: Browser; screen: Screen },
  email: string
): Promise<void> {
  await browser.clearCookies()
  await app.open('/en/sign-in')
  await screen.getByLabel('Email').fill(email)
  await screen.getByLabel('Password').fill(PASSWORD)
  await screen.getByRole('button', 'Sign in').click()
  await browser.waitForURL(/\/en\/app/)
}

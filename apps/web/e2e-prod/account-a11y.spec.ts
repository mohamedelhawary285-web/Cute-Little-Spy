import { expect, test, type Page, type TestInfo } from '@playwright/test'

import { meetsWcag } from '../e2e/invitations-page'
import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }
import { freshTeam, invitation, newAddress, removeTeam, spendLinkTries } from './invitations'
import {
  forgetTries,
  link,
  newVisitor,
  PASSWORD,
  person,
  removeMemberships,
  spendTries,
  sql
} from './people'

/**
 * WCAG 2.2 AA on the account pages (spec 002 T097; SC-011): no serious fault
 * in either theme, language or width, in every state a visitor can reach.
 * Real GoTrue, real API, production build. The administration pages are in
 * `e2e/admin-a11y.spec.ts`.
 *
 * Run through `pnpm e2e:prod`. No email is sent: a link is asked for only with
 * an address that has no account.
 */

test.skip(
  !process.env.E2E_PROD_API_BASE_URL || !process.env.E2E_PROD_CLIENT_ADDRESS_HEADER,
  'run through `pnpm e2e:prod`'
)
test.describe.configure({ timeout: 120_000 })
test.use({ contextOptions: { reducedMotion: 'reduce' } })

const DOMAIN = 'a11y.example'
const INVITE = '/invite/accept'

const localeOf = (info: TestInfo) => info.project.name as 'en' | 'ar'
const words = (info: TestInfo) => (localeOf(info) === 'ar' ? ar : en).Account
const mail = (name: string, info: TestInfo) => `${name}-${localeOf(info)}@${DOMAIN}`
/** A team of this spec's own: `join.spec.ts` may be running. */
const team = (info: TestInfo) => `a11y-${localeOf(info)}`

const addresses: string[] = []
const visitors: string[] = []
let visitor = ''

async function open(page: Page, info: TestInfo, path: string) {
  // From an empty page: a new fragment alone would not load the page again.
  await page.goto('about:blank')
  await page.goto(`/${localeOf(info)}${path}`)
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )
}
const isAt = (page: Page, info: TestInfo, path: string) =>
  expect(page).toHaveURL((url) => url.pathname === `/${localeOf(info)}${path}`)
const heading = (page: Page, name: string) =>
  page.getByRole('heading', { level: 1, name, exact: true })
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const field = (page: Page, name: string) => page.getByLabel(name, { exact: true })
/** Next's route announcer is an alert too, and always empty. */
const alert = (page: Page, text: string | RegExp) =>
  page.getByRole('alert').filter({ hasText: text })

async function signIn(page: Page, info: TestInfo, email: string, password = PASSWORD) {
  const t = words(info)
  addresses.push(email)
  await open(page, info, '/sign-in')
  await field(page, t.email).fill(email)
  await field(page, t.password).fill(password)
  await button(page, t.signIn).click()
}
const invite = (page: Page, info: TestInfo, email: string) =>
  open(page, info, `${INVITE}#token=${invitation(email, localeOf(info), team(info))}`)

test.beforeAll(({}, info) => {
  freshTeam(localeOf(info), team(info))
})
test.beforeEach(async ({ context }) => {
  visitor = await newVisitor(context)
  visitors.push(visitor)
})
test.afterAll(({}, info) => {
  forgetTries(addresses, visitors)
  removeMemberships(localeOf(info), DOMAIN)
  removeTeam(localeOf(info), team(info))
})

test('sign-in: the form, a way back, and both refusals', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, '/sign-in')
  await meetsWcag(page, 'the form', heading(page, t.title))
  await page.goto(`/${localeOf(info)}/app/comparison`)
  await isAt(page, info, '/sign-in')
  await meetsWcag(page, 'with a way back', page.getByText(t.back))

  await signIn(page, info, mail('ghost', info), 'not-the-password-1')
  await meetsWcag(page, 'a wrong password', alert(page, t.problems.credentials))
  spendTries(mail('limit', info))
  await signIn(page, info, mail('limit', info))
  await meetsWcag(page, 'too many tries', alert(page, /\d{1,2}:\d{2}/))
})

test('forgot password: the form, an empty field, and the answer', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, '/forgot-password')
  await expect(button(page, t.send)).toBeVisible()
  await meetsWcag(page, 'the form', heading(page, t.setNew))
  await button(page, t.send).click()
  await meetsWcag(page, 'an empty field', alert(page, t.problems.emailEmpty))
  addresses.push(mail('ghost', info))
  await field(page, t.email).fill(mail('ghost', info))
  await button(page, t.send).click()
  await meetsWcag(page, 'the answer', heading(page, t.sent))
})

test('an email link: both kinds, a dead one, and the new password', async ({ page }, info) => {
  const t = words(info)
  const email = person(mail('link', info))
  const confirm = (type: string) => `/auth/confirm?token_hash=${link(email)}&type=${type}`
  await open(page, info, confirm('email'))
  await meetsWcag(page, 'a sign-in link', heading(page, t.finish))
  await open(page, info, '/auth/confirm?token_hash=used&type=email')
  await button(page, t.signIn).click()
  await meetsWcag(page, 'a dead link', heading(page, t.dead))

  await open(page, info, confirm('recovery'))
  await meetsWcag(page, 'a password link', heading(page, t.setNew))
  await button(page, t.continue).click()
  await isAt(page, info, '/reset-password')
  await meetsWcag(page, 'the new password', heading(page, t.choose))
  await field(page, t.newPassword).fill('beans')
  await meetsWcag(page, 'what it still lacks', page.getByRole('main').getByText(/5/))
  await button(page, t.save).click()
  await meetsWcag(page, 'the password is refused', alert(page, '5'))
})

test('an invitation: no link, a new person, and one with an account', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, INVITE)
  await meetsWcag(page, 'no link', heading(page, t.join.noLink))

  await invite(page, info, newAddress(localeOf(info)))
  await expect(field(page, t.join.nameLabel)).toBeVisible()
  await meetsWcag(page, 'a new person', heading(page, t.join.open))
  await button(page, t.join.accept).click()
  await meetsWcag(page, 'no name', alert(page, t.join.nameEmpty))
  await field(page, t.join.nameLabel).fill('Test Person')
  await field(page, t.email).fill(mail('ghost', info))
  await field(page, t.password).fill('fresh-beans-1')
  await field(page, t.confirmPassword).fill('other-beans-1')
  await button(page, t.join.accept).click()
  await meetsWcag(page, 'two passwords', alert(page, t.problems.mismatch))

  const known = person(mail('known', info))
  sql(`update auth.users set last_sign_in_at = now() where email = :'email';`, { email: known })
  await invite(page, info, known)
  await meetsWcag(page, 'sign in first', heading(page, t.join.signIn))
})

test('an invitation: signed in, without a name, and for somebody else', async ({ page }, info) => {
  const t = words(info)
  const known = person(mail('invited', info))
  await signIn(page, info, known)
  await isAt(page, info, '/no-tenant')
  await invite(page, info, known)
  await meetsWcag(page, 'ready', heading(page, t.join.ready))

  // An account that brought no name: its profile has what stands before the @.
  sql(
    `update auth.users set raw_user_meta_data = '{}' where email = :'email';
     update public.profiles set full_name = split_part(:'email', '@', 1)
      where user_id = (select id from auth.users where email = :'email');`,
    { email: known }
  )
  await button(page, t.join.accept).click()
  await meetsWcag(page, 'no name yet', heading(page, t.join.name))
  await button(page, t.join.accept).click()
  await meetsWcag(page, 'an empty name', alert(page, t.join.nameEmpty))

  await invite(page, info, newAddress(localeOf(info)))
  await button(page, t.join.accept).click()
  await expect(button(page, t.join.changePerson)).toBeVisible()
  await meetsWcag(page, 'for another address', heading(page, t.join.unusable))
})

test('an invitation: unusable, and too many tries', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, `${INVITE}#token=no-such-invitation`)
  await meetsWcag(page, 'unusable', heading(page, t.join.unusable))
  spendLinkTries(visitor)
  await invite(page, info, newAddress(localeOf(info)))
  await meetsWcag(page, 'too many tries', alert(page, /\d{1,2}:\d{2}/))
})

test('an invitation without JavaScript', async ({ page }, info) => {
  // axe needs scripts itself. So the page gets none of its own, and the style for
  // a browser without them; that such a browser shows this is in `join.spec.ts`.
  await page.route('**/_next/static/**/*.js', (route) => route.abort())
  await page.route('**/_next/static/**/*.css', async (route) => {
    const answer = await route.fetch()
    const body = (await answer.text()).replace('(scripting:none)', '(scripting:enabled)')
    await route.fulfill({ response: answer, body })
  })
  await page.goto(`/${localeOf(info)}${INVITE}`)
  await meetsWcag(page, 'no JavaScript', heading(page, words(info).join.noScript))
})

test('no team, several teams, and a suspended one', async ({ page }, info) => {
  const t = words(info)
  const email = person(mail('teams', info))
  await signIn(page, info, email)
  await isAt(page, info, '/no-tenant')
  await meetsWcag(page, 'no team', heading(page, t.noTenantTitle))

  const join = (slugs: string) =>
    sql(
      `insert into public.memberships (tenant_id, user_id, role)
       select t.id, u.id, 'viewer' from public.tenants t, auth.users u
        where t.slug = any(string_to_array(:'slugs', ',')) and u.email = :'email';`,
      { slugs, email }
    )
  join('dormant')
  await page.goto(`/${localeOf(info)}/enter`)
  await isAt(page, info, '/suspended')
  await meetsWcag(
    page,
    'suspended',
    heading(page, t.suspendedTitle.replace('<team></team>', 'Dormant Co'))
  )
  join('acme,globex')
  await page.goto(`/${localeOf(info)}/enter`)
  await isAt(page, info, '/choose-tenant')
  await expect(page.getByRole('link', { name: /Dormant Co/ })).toContainText(t.suspended)
  await meetsWcag(page, 'several teams', heading(page, t.chooseTitle))
})

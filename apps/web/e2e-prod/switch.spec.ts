import { randomBytes } from 'node:crypto'

import { expect, test, type Page, type TestInfo } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }
import { forgetTries, PASSWORD, person, sql } from './people'

/**
 * A person changes between teams (spec 002 T081; story 6, scenarios 1 to 4;
 * FR-039 to FR-041, SC-010 / FB-003). Real GoTrue, real API, production build,
 * in both languages. The words of the switch are the ones of the design (T079).
 *
 * Run through `pnpm e2e:prod`.
 */

const VISITOR_HEADER = process.env.E2E_PROD_CLIENT_ADDRESS_HEADER ?? ''
test.skip(!process.env.E2E_PROD_API_BASE_URL || !VISITOR_HEADER, 'run through `pnpm e2e:prod`')

const WORDS = {
  en: {
    open: (team: string) => `Switch team. You are in ${team}`,
    title: 'Switch team',
    here: 'You are here',
    gone: 'You are no longer in Globex Trading, so you are still in Acme Retail.',
    elsewhere: 'You switched to Globex Trading in another tab.',
    go: 'Go to Globex Trading'
  },
  ar: {
    open: (team: string) => `تبديل الفريق. أنت في ${team}`,
    title: 'تبديل الفريق',
    here: 'أنت هنا',
    gone: 'لم تعد ضمن فريق Globex Trading، لذلك ما زلت في فريق Acme Retail.',
    elsewhere: 'انتقلت إلى فريق Globex Trading في علامة تبويب أخرى.',
    go: 'انتقل إلى Globex Trading'
  }
}
type Team = 'acme' | 'globex' | 'dormant'
const NAMES = { acme: 'Acme Retail', globex: 'Globex Trading', dormant: 'Dormant Co' }

const localeOf = (info: TestInfo) => info.project.name as 'en' | 'ar'
const words = (info: TestInfo) => WORDS[localeOf(info)]
const messages = (info: TestInfo) => (localeOf(info) === 'ar' ? ar : en)

const visitors: string[] = []
const addresses: string[] = []

/** A person of this test's own, in exactly these teams. */
function memberOf(name: string, info: TestInfo, teams: Partial<Record<Team, string>>): string {
  const email = person(`${name}-${localeOf(info)}@switch.example`)
  leave(email)
  for (const [slug, role] of Object.entries(teams)) {
    sql(
      `insert into public.memberships (tenant_id, user_id, role)
       select t.id, u.id, :'role' from public.tenants t, auth.users u
        where t.slug = :'slug' and u.email = :'email';`,
      { email, slug, role }
    )
  }
  addresses.push(email)
  return email
}
/** Takes the person out of one team, or out of all. */
function leave(email: string, slug = ''): void {
  sql(
    `delete from public.memberships m using auth.users u, public.tenants t
      where u.id = m.user_id and t.id = m.tenant_id and u.email = :'email'
        and (:'slug' = '' or t.slug = :'slug');`,
    { email, slug }
  )
}

async function signIn(page: Page, info: TestInfo, email: string) {
  const t = messages(info).Account
  await page.goto(`/${localeOf(info)}/sign-in`)
  await hydrated(page)
  await page.getByLabel(t.email, { exact: true }).fill(email)
  await page.getByLabel(t.password, { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: t.signIn, exact: true }).click()
}
const hydrated = (page: Page) =>
  page.waitForFunction(() => document.documentElement.getAttribute('data-hydrated') === 'true')
const isAt = (page: Page, info: TestInfo, path: string) =>
  expect(page).toHaveURL((url) => url.pathname === `/${localeOf(info)}${path}`)
const navigation = (page: Page, info: TestInfo) =>
  page.getByRole('navigation', { name: messages(info).Shell.main })
const opener = (page: Page, info: TestInfo, team: Team) =>
  page.getByRole('button', { name: words(info).open(NAMES[team]) })
const dialog = (page: Page, info: TestInfo) => page.getByRole('dialog', { name: words(info).title })
/** Next's route announcer is an alert too, and always empty. */
const alert = (page: Page) => page.getByRole('alert').filter({ hasText: /\S/ })

async function chooseFirst(page: Page, info: TestInfo, team: Team) {
  await isAt(page, info, '/choose-tenant')
  await page.getByRole('link', { name: new RegExp(NAMES[team]) }).click()
}
async function switchTo(page: Page, info: TestInfo, from: Team, to: Team) {
  await hydrated(page)
  await opener(page, info, from).click()
  await dialog(page, info)
    .getByRole('button', { name: new RegExp(NAMES[to]) })
    .click()
}

test.beforeEach(async ({ context }) => {
  // Each browser is a visitor of its own, so no test uses up another's tries.
  const raw = `2001:db8::${randomBytes(2).toString('hex')}:${randomBytes(2).toString('hex')}`
  const visitor = new URL(`http://[${raw}]`).hostname.slice(1, -1)
  visitors.push(visitor)
  await context.setExtraHTTPHeaders({ [VISITOR_HEADER]: visitor })
})
test.afterAll(() => {
  addresses.forEach((email) => leave(email))
  forgetTries(addresses, visitors)
})

test('sc.1: switching opens the first page of the other team, with its data and role', async ({
  page
}, info) => {
  const t = messages(info).Shell
  const email = memberOf('both', info, { acme: 'admin', globex: 'field_supervisor' })
  await signIn(page, info, email)
  await chooseFirst(page, info, 'acme')
  await isAt(page, info, '/app')
  const menu = navigation(page, info)
  await expect(menu.getByRole('link', { name: t.admin.members })).toBeVisible()

  await switchTo(page, info, 'acme', 'globex')
  await isAt(page, info, '/app/my-area')
  await expect(opener(page, info, 'globex')).toBeVisible()
  await expect(menu.getByRole('link', { name: t.admin.members })).toHaveCount(0)
  await expect(menu.getByRole('link', { name: t.dashboard })).toHaveCount(0)

  // Nothing of the team before comes back with the Back button either.
  await page.goBack()
  await expect(opener(page, info, 'globex')).toBeVisible()
  await expect(page.getByText(NAMES.acme)).toHaveCount(0)
})

test('sc.2: with one team its name is shown, and no switch', async ({ page }, info) => {
  await signIn(page, info, memberOf('single', info, { acme: 'viewer' }))
  await isAt(page, info, '/app')
  await expect(page.getByText(NAMES.acme, { exact: true }).filter({ visible: true })).toBeVisible()
  await expect(opener(page, info, 'acme')).toHaveCount(0)
})

test('sc.3: signing in again returns to the team used last, or asks', async ({ page }, info) => {
  const t = messages(info).Shell
  const email = memberOf('again', info, { acme: 'viewer', globex: 'viewer', dormant: 'viewer' })
  await signIn(page, info, email)
  await chooseFirst(page, info, 'acme')
  await switchTo(page, info, 'acme', 'globex')
  await expect(opener(page, info, 'globex')).toBeVisible()

  await page.getByRole('button', { name: t.signOut }).click()
  await isAt(page, info, '/sign-in')
  await signIn(page, info, email)
  await isAt(page, info, '/app')
  await expect(opener(page, info, 'globex')).toBeVisible()

  // No longer a member of it: the one other usable team opens by itself.
  await page.getByRole('button', { name: t.signOut }).click()
  await isAt(page, info, '/sign-in')
  leave(email, 'globex')
  await signIn(page, info, email)
  await isAt(page, info, '/app')
  await expect(opener(page, info, 'acme')).toBeVisible()
})

test('sc.4: a suspended team is marked, and the others still work', async ({ page }, info) => {
  const teams = { acme: 'viewer', globex: 'viewer', dormant: 'viewer' }
  await signIn(page, info, memberOf('three', info, teams))
  await chooseFirst(page, info, 'acme')
  await hydrated(page)
  await opener(page, info, 'acme').click()
  const row = (team: Team) =>
    dialog(page, info).getByRole('listitem').filter({ hasText: NAMES[team] })
  await expect(row('acme')).toContainText(words(info).here)
  await expect(row('dormant')).toContainText(messages(info).Account.suspended)
  await expect(row('dormant').getByRole('button')).toHaveCount(0)
  await row('globex').getByRole('button').click()
  await expect(opener(page, info, 'globex')).toBeVisible()
})

test('a team the person has just left is refused, and they stay', async ({ page }, info) => {
  const email = memberOf('left', info, { acme: 'viewer', globex: 'viewer' })
  await signIn(page, info, email)
  await chooseFirst(page, info, 'acme')
  await hydrated(page)
  await opener(page, info, 'acme').click()
  leave(email, 'globex')
  await dialog(page, info)
    .getByRole('button', { name: new RegExp(NAMES.globex) })
    .click()
  await expect(alert(page)).toHaveText(words(info).gone)
  await page.reload()
  await expect(page.getByText(NAMES.acme, { exact: true }).filter({ visible: true })).toBeVisible()
  await expect(opener(page, info, 'acme')).toHaveCount(0)
})

test('a form open in another tab is not saved into the new team', async ({ page }, info) => {
  const t = messages(info).Records
  const email = memberOf('tabs', info, { acme: 'analyst', globex: 'analyst' })
  await signIn(page, info, email)
  await chooseFirst(page, info, 'acme')
  await isAt(page, info, '/app')

  const form = await page.context().newPage()
  await form.goto(`/${localeOf(info)}/app/competitors`)
  await hydrated(form)
  await form.getByRole('button', { name: t.competitor.add }).click()
  const name = `Two tabs ${randomBytes(4).toString('hex')}`
  await form.getByLabel(t.competitor.name, { exact: true }).fill(name)

  await switchTo(page, info, 'acme', 'globex')
  await expect(opener(page, info, 'globex')).toBeVisible()
  // The other tab says so, and what was typed is still there.
  await expect(form.getByText(words(info).elsewhere)).toBeAttached()
  await expect(form.getByLabel(t.competitor.name, { exact: true })).toHaveValue(name)

  await form.getByRole('button', { name: t.competitor.save }).click()
  await expect(form.getByText(t.errors.teamChanged)).toBeVisible()
  expect(sql(`select count(*) from public.companies where name = :'name';`, { name })).toBe('0')

  await form.keyboard.press('Escape')
  await form.getByRole('link', { name: words(info).go }).click()
  await isAt(form, info, '/app')
  await expect(opener(form, info, 'globex')).toBeVisible()
})

test('in another tab, the next page is a whole page of the new team', async ({ page }, info) => {
  const t = messages(info).Shell
  const email = memberOf('menu', info, { acme: 'viewer', globex: 'viewer' })
  await signIn(page, info, email)
  await chooseFirst(page, info, 'acme')
  await isAt(page, info, '/app')
  const other = await page.context().newPage()
  await other.goto(`/${localeOf(info)}/app`)
  await hydrated(other)
  await switchTo(page, info, 'acme', 'globex')
  await expect(other.getByText(words(info).elsewhere)).toBeVisible()

  // Never the menu and companies of one team around the page of another.
  await navigation(other, info).getByRole('link', { name: t.competitors, exact: true }).click()
  await isAt(other, info, '/app/competitors')
  await expect(opener(other, info, 'globex')).toBeVisible()
  await expect(other.getByText(NAMES.acme)).toHaveCount(0)
})

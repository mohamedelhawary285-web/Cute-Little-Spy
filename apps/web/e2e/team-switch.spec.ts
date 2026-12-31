import { randomUUID } from 'node:crypto'

import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page, type TestInfo } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }

/**
 * The team name and the switch on the page (spec 002 T082; FR-039 to FR-041,
 * design T079), in both languages. Real sessions, roles and the refused save
 * are in e2e-prod/switch.spec.ts. The teams are `teamsOf` in mock-records.mjs.
 */

const localeOf = (info: TestInfo) => info.project.name as 'en' | 'ar'
const words = (info: TestInfo) => (localeOf(info) === 'ar' ? ar : en)
const fill = (text: string, other: string, team = '') =>
  text.replace('<other></other>', other).replace('<team></team>', team)
const AXE = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']
const PHONE = { width: 390, height: 844 }
/** One page with the new look, one with the earlier look. */
const PAGES = ['/app/admin/members', '/app/competitors']

async function open(
  page: Page,
  info: TestInfo,
  path: string,
  tenant = `owner-teams-${randomUUID()}`
) {
  await page
    .context()
    .addCookies([{ name: 'active-tenant', value: tenant, url: info.project.use.baseURL! }])
  await page.goto(`/${localeOf(info)}${path}`)
  await hydrated(page)
}
const hydrated = (page: Page) =>
  page.waitForFunction(() => document.documentElement.getAttribute('data-hydrated') === 'true')
const opener = (page: Page, info: TestInfo, team = 'Dune Coffee') =>
  page
    .getByRole('button', { name: `${words(info).Shell.team.switchFrom} ${team}` })
    .filter({ visible: true })
    .first()
const dialog = (page: Page, info: TestInfo) =>
  page.getByRole('dialog', { name: words(info).Shell.team.switch })
const row = (page: Page, info: TestInfo, team: string) =>
  dialog(page, info).getByRole('listitem').filter({ hasText: team })

for (const path of PAGES) {
  test(`${path}: one team is a name without a button`, async ({ page }, info) => {
    await open(page, info, path, `owner-${randomUUID()}`)
    const name = page.locator('bdi:visible', { hasText: /^Dune Coffee$/ }).first()
    await expect(name).toBeVisible()
    await expect(opener(page, info)).toHaveCount(0)
    await page.setViewportSize(PHONE)
    await expect(name).toBeVisible()
  })

  for (const phone of [false, true]) {
    test(`${path}: the switch lists every team, ${phone ? 'phone' : 'desktop'}`, async ({
      page
    }, info) => {
      const t = words(info)
      if (phone) await page.setViewportSize(PHONE)
      await open(page, info, path)
      await expect(opener(page, info)).toContainText(t.Account.roles.owner)
      await opener(page, info).click()

      await expect(row(page, info, 'Dune Coffee')).toContainText(t.Shell.team.here)
      await expect(row(page, info, 'Cedar Market')).toContainText(t.Account.suspended)
      await expect(dialog(page, info).getByRole('listitem').getByRole('button')).toHaveCount(1)
      await expect(dialog(page, info)).toContainText(t.Shell.team.unsaved)
      const found = await new AxeBuilder({ page }).withTags(AXE).include('dialog[open]').analyze()
      expect(found.violations).toEqual([])
      const wide = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      )
      expect(wide).toBeLessThanOrEqual(0)

      await page.keyboard.press('Escape')
      await expect(dialog(page, info)).toHaveCount(0)
      await expect(opener(page, info)).toBeFocused()
    })
  }
}

test('switching loads the first page of the other team', async ({ page }, info) => {
  await open(page, info, '/app/admin/members')
  await opener(page, info).click()
  await row(page, info, 'Palm Bakery').getByRole('button').click()
  await expect(page).toHaveURL((url) => url.pathname === `/${localeOf(info)}/app`)
  await expect(opener(page, info, 'Palm Bakery')).toContainText(words(info).Account.roles.viewer)
})

test('a team they have just left is refused, and leaves the list', async ({ page }, info) => {
  const t = words(info).Shell.team
  await open(page, info, '/app/competitors', `owner-teams2-${randomUUID()}`)
  await opener(page, info).click()
  await row(page, info, 'Palm Bakery').getByRole('button').click()
  await expect(dialog(page, info).getByRole('alert')).toHaveText(
    fill(t.problems.gone, 'Palm Bakery', 'Dune Coffee')
  )
  await expect(row(page, info, 'Palm Bakery')).toHaveCount(0)
})

test('an answer that never comes says that it failed', async ({ page }, info) => {
  await open(page, info, '/app/competitors')
  await opener(page, info).click()
  await page.route('**/app/competitors', (route) =>
    route.request().method() === 'POST' ? route.abort() : route.continue()
  )
  await row(page, info, 'Palm Bakery').getByRole('button').click()
  await expect(dialog(page, info).getByRole('alert')).toHaveText(
    words(info).Shell.team.problems.failed
  )
  await expect(row(page, info, 'Palm Bakery').getByRole('button')).toBeEnabled()
})

test('closing the list does not allow a second switch meanwhile', async ({ page }, info) => {
  await open(page, info, '/app/competitors')
  let sent = 0
  await page.route('**/app/competitors', (route) => {
    // The answer never comes, so the first switch stays on its way.
    if (route.request().method() === 'POST') sent += 1
    else return route.continue()
  })
  await opener(page, info).click()
  await row(page, info, 'Palm Bakery').getByRole('button').click()
  await expect.poll(() => sent).toBe(1)
  await page.keyboard.press('Escape')
  await expect(dialog(page, info)).toHaveCount(0)
  await opener(page, info).click()
  const again = row(page, info, 'Palm Bakery').getByRole('button')
  await expect(again).toContainText(words(info).Shell.team.opening)
  await again.click({ force: true })
  await page.waitForTimeout(300)
  expect(sent).toBe(1)
})

test('a page passes on a newer choice it has heard of', async ({ page }, info) => {
  await open(page, info, '/app/competitors')
  const helper = await page.context().newPage()
  await helper.goto(`/${localeOf(info)}/sign-in`)
  const answer = await helper.evaluate(
    () =>
      new Promise((done) => {
        const later = Date.now() + 60_000
        const gone = new BroadcastChannel('team')
        gone.postMessage({ id: 'viewer-teams-new', at: later })
        const late = new BroadcastChannel('team')
        late.onmessage = ({ data }) => data.id === 'viewer-teams-new' && done(data.at - later)
        gone.close()
        setTimeout(() => late.postMessage({ id: 'owner-teams-old', at: 1 }), 300)
      })
  )
  expect(answer).toBe(0)
})

test('a page that arrives late does not pass for the newest choice', async ({ page }, info) => {
  await open(page, info, '/app/competitors')
  const helper = await page.context().newPage()
  await helper.goto(`/${localeOf(info)}/sign-in`)
  // As a page drawn long ago that only now starts to work.
  const answer = await helper.evaluate(
    () =>
      new Promise((done) => {
        const channel = new BroadcastChannel('team')
        channel.onmessage = ({ data }) => done(data.id)
        channel.postMessage({ id: 'viewer-teams-old', at: 1 })
      })
  )
  expect(answer).toMatch(/^owner-teams-/)
  await expect(page.getByRole('link', { name: /Your team|فريقك|Palm Bakery/ })).toHaveCount(0)
})

test('another tab says so, and its next page is whole', async ({ page }, info) => {
  const t = words(info).Shell
  await open(page, info, '/app/competitors')
  const other = await page.context().newPage()
  await other.goto(`/${localeOf(info)}/app/admin/members`)
  await hydrated(other)
  await expect(page.getByText(t.team.here)).toHaveCount(0)

  await opener(other, info).click()
  await row(other, info, 'Palm Bakery').getByRole('button').click()
  await expect(opener(other, info, 'Palm Bakery')).toBeVisible()
  await hydrated(other)

  const notice = page.getByRole('status').filter({ hasText: 'Palm Bakery' })
  await expect(notice).toContainText(fill(t.team.elsewhere, 'Palm Bakery', 'Dune Coffee'))
  await expect(notice.getByRole('link')).toHaveText(fill(t.team.go, 'Palm Bakery'))
  const found = await new AxeBuilder({ page }).withTags(AXE).analyze()
  expect(found.violations).toEqual([])

  // Back to the first team in the other tab: this page is right again.
  await opener(other, info, 'Palm Bakery').click()
  await row(other, info, 'Dune Coffee').getByRole('button').click()
  await expect(opener(other, info)).toBeVisible()
  await expect(notice).toHaveCount(0)
  await hydrated(other)

  await opener(other, info).click()
  await row(other, info, 'Palm Bakery').getByRole('button').click()
  await expect(notice).toHaveCount(1)
  await page.getByRole('link', { name: t.comparison, exact: true }).click()
  await expect(page).toHaveURL((url) => url.pathname === `/${localeOf(info)}/app/comparison`)
  await expect(opener(page, info, 'Palm Bakery')).toBeVisible()
  await expect(notice).toHaveCount(0)
})

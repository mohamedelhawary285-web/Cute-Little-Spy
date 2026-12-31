import { randomUUID } from 'node:crypto'

import { expect, test, type Page, type TestInfo } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }

/**
 * Spec 015 US14, scenarios 1-4, V30, V31 and SC-010 (T117), in both languages.
 * The answers come from e2e/mock-market.mjs; the tenant's name sets the case.
 */

const BETA = '/app/competitors/22222222-2222-2222-2222-222222222222'
const DECEMBER = '/app?period_start=2026-12-01'

const words = (info: TestInfo) => (info.project.name === 'ar' ? ar : en)

async function open(page: Page, info: TestInfo, path = DECEMBER, mode = 'analyst') {
  const url = info.project.use.baseURL!
  await page
    .context()
    .addCookies([{ name: 'active-tenant', value: `${mode}-${randomUUID()}`, url }])
  await page.goto(`/${info.project.name}${path}`)
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )
}
const main = (page: Page) => page.getByRole('main')
const title = (page: Page) => page.getByRole('heading', { level: 1 })
const rowOf = (page: Page, name: string) => page.getByRole('row').filter({ hasText: name })
const fill = (text: string, values: Record<string, string | number>) =>
  text.replace(/\{(\w+)\}/g, (_, name: string) => String(values[name]))

test('sc.1: a Viewer sees the figures, the index and the news, and no work', async ({
  page
}, info) => {
  const t = words(info).Dashboard
  await open(page, info, DECEMBER, 'viewer')
  await expect(title(page)).toHaveText(fill(t.below, { pct: 4 }))

  // Every company on the line, the dearest last.
  const line = page.locator('[data-standing="across"]')
  await expect(line.getByRole('listitem')).toHaveText([
    /Gamma\s*72/,
    /Delta\s*88/,
    /Acme.*96/,
    /Epsilon\s*104/,
    /Beta\s*120/
  ])
  await expect(line).toContainText(t.index.average)

  // The other figures, with the records behind each and the time of the data.
  const total = page.locator('tfoot')
  await expect(total).toContainText(/2026: 1 .* 1 /)
  await expect(total).toContainText('24')
  await expect(total).toContainText(fill(t.table.unplaced, { count: 1 }))
  await expect(total).toContainText('3')
  // 07:40 UTC is 10:40 in the customer's timezone.
  await expect(main(page)).toContainText('10:40')

  const news = page.getByRole('region', { name: t.changed })
  await expect(news.getByRole('listitem')).toHaveCount(5)
  await expect(news).toContainText('SAR 72.00')
  await expect(main(page)).not.toContainText(t.needsWork)
})

test('sc.2: an Analyst sees each thing that waits, with one action', async ({ page }, info) => {
  const t = words(info).Dashboard.work
  await open(page, info)
  const work = page.getByRole('region', { name: words(info).Dashboard.needsWork })
  await expect(work.locator('> ul > li')).toHaveCount(3)

  // Several places: the action lists them, with what no page shows yet.
  const review = work.locator('details').filter({ hasText: t.review.action })
  await expect(review.getByRole('link').first()).toBeHidden()
  await review.locator('summary').press('Enter')
  await expect(review.getByRole('link')).toHaveCount(4)
  await expect(review).toContainText(fill(t.at.elsewhere, { count: 2 }))

  // One place: the action goes there.
  await work.getByRole('link', { name: t.location.action }).click()
  await expect(page).toHaveURL(new RegExp(`${BETA}/branches$`))
  await expect(main(page)).toContainText('Al Rawdah')
})

test('sc.3: without prices the index says what is missing and shows no number', async ({
  page
}, info) => {
  const t = words(info).Dashboard.missing
  for (const [mode, what] of [
    ['unpriced', t.ours],
    ['alone', t.theirs],
    ['nobody', t.competitors]
  ] as const) {
    await open(page, info, DECEMBER, mode)
    await expect(title(page)).toContainText(what.title.replace(/\{month\}.*/, '').trim())
    await expect(main(page)).toContainText(what.text)
    await expect(title(page)).not.toContainText('%')
    await expect(page.locator('[data-standing]')).toHaveCount(0)
  }
})

test('sc.4: a Field Supervisor is refused, and is not offered the pages (V30)', async ({
  page
}, info) => {
  const t = words(info)
  // The dashboard is not theirs either: it sends them to "My area" (spec 002 FR-002).
  await open(page, info, DECEMBER, 'supervisor')
  await expect(page).toHaveURL(/\/app\/my-area$/)
  await expect(page.locator('tfoot')).toHaveCount(0)
  for (const path of ['/app/competitors', '/app/competitors/price-changes']) {
    await open(page, info, path, 'supervisor')
    await expect(title(page)).toHaveText(t.Records.page.forbidden)
    await expect(page.locator('tfoot')).toHaveCount(0)
    await expect(page.getByRole('link', { name: t.Shell.competitors, exact: true })).toHaveCount(0)
  }
})

test('the index says when it is late, being worked out or not loaded', async ({ page }, info) => {
  const t = words(info).Dashboard
  await open(page, info, DECEMBER, 'stale')
  await expect(main(page)).toContainText(t.recomputing)
  await expect(title(page)).toHaveText(fill(t.below, { pct: 4 }))
  await open(page, info, DECEMBER, 'failed')
  await expect(main(page)).toContainText(t.failed)
  await expect(main(page)).not.toContainText('TimeoutError')
  await open(page, info, DECEMBER, 'computing')
  await expect(title(page)).toHaveText(t.computing)
  // The comparison failing hides nothing else.
  await open(page, info, DECEMBER, 'noindex')
  await expect(title(page)).toHaveText(t.notLoaded)
  await expect(page.locator('tfoot')).toContainText('24')
  await open(page, info, DECEMBER, 'broken')
  await expect(title(page)).toHaveText(words(info).Records.page.failed)
})

test('the figures do not wait for an index that takes long', async ({ page }, info) => {
  const t = words(info).Dashboard
  const url = info.project.use.baseURL!
  await page.context().addCookies([{ name: 'active-tenant', value: `slow-${randomUUID()}`, url }])
  await page.goto(`/${info.project.name}${DECEMBER}`, { waitUntil: 'commit' })
  await expect(title(page)).toHaveText(t.computing)
  await expect(page.locator('tfoot')).toContainText('24')
  // It takes its place without a reload.
  await expect(title(page)).toHaveText(fill(t.below, { pct: 4 }))
  await expect(page.locator('figure[aria-label]').first()).toBeVisible()
  await expect(title(page)).toHaveCount(1)
})

test('a click answers at once, before the figures are there', async ({ page }, info) => {
  await open(page, info, '/app/competitors', 'slow')
  const t = words(info)
  await page.getByRole('navigation').getByRole('link', { name: t.Dashboard.title }).first().click()
  await expect(page.getByRole('status').filter({ hasText: t.States.loading })).toBeAttached()
  await expect(page.locator('tfoot')).toContainText('24')
})

test('V31: a figure opens a list with as many records', async ({ page }, info) => {
  await open(page, info)
  const beta = () => rowOf(page, 'Beta')
  await beta()
    .getByRole('link', { name: /^Beta.* 5/ })
    .click()
  await expect(page).toHaveURL(new RegExp(`${BETA}/products$`))
  await expect(page.locator('main tbody tr')).toHaveCount(5)

  await page.goBack()
  await beta().locator('[href*="status=running"]').click()
  await expect(page).toHaveURL(/status=running/)
  await expect(page.locator('main tbody tr').filter({ hasText: 'Winter mornings' })).toHaveCount(1)

  await page.goBack()
  await page.locator('tfoot').getByRole('link').click()
  await expect(page).toHaveURL(/price-changes\?month=2026-12-01/)
  await expect(page.locator('main tbody tr')).toHaveCount(2)
  await expect(rowOf(page, 'Espresso capsules')).toContainText('SAR 31.50')
})

test('SC-010: every company page is at most three interactions away', async ({ page }, info) => {
  const t = words(info)
  for (const tab of ['products', 'branches', 'campaigns'] as const) {
    await open(page, info)
    await rowOf(page, 'Gamma').getByRole('link', { name: 'Gamma', exact: true }).click() // 1
    await expect(page).toHaveURL(/3333\/products$/)
    if (tab === 'products') continue
    await page.getByRole('link', { name: t.Shell.tabs[tab], exact: true }).first().click() // 2
    await expect(page).toHaveURL(new RegExp(`3333/${tab}$`))
  }
})

test('choosing a month changes the figures', async ({ page }, info) => {
  await open(page, info)
  await page.getByLabel(words(info).Dashboard.period).selectOption('2026-10-01')
  await page.getByRole('button', { name: words(info).Dashboard.show }).click()
  await expect(page).toHaveURL(/period_start=2026-10-01/)
  await expect(page.locator('tfoot')).toContainText(/1 .*0 /)
  // Whatever an address says, the page opens on a real month.
  await open(page, info, '/app?period_start=2026-13-45')
  await expect(page.locator('tfoot')).toBeVisible()
})

test('on a phone the line stands up and nothing runs off the page', async ({ page }, info) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await open(page, info)
  const line = page.locator('[data-standing="down"]')
  await expect(line).toBeVisible()
  await expect(page.locator('[data-standing="across"]')).toBeHidden()
  await expect(line.getByRole('listitem')).toHaveText([
    /120\s*Beta/,
    /104\s*Epsilon/,
    new RegExp(words(info).Dashboard.index.average),
    /96\s*Acme/,
    /88\s*Delta/,
    /72\s*Gamma/
  ])
  await expect(main(page).getByRole('table')).toHaveCount(0)
  const list = main(page).getByRole('list', { name: words(info).Dashboard.table.label })
  await expect(list.getByRole('listitem')).toHaveCount(4)
  const wider = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(await wider()).toBeLessThanOrEqual(0)
  for (const path of ['/app/competitors', '/app/competitors/price-changes?month=2026-12-01']) {
    await open(page, info, path)
    expect(await wider()).toBeLessThanOrEqual(0)
  }
})

test('the competitors page finds one, and adds one that waits for approval', async ({
  page
}, info) => {
  const t = words(info).Records
  await open(page, info, '/app/competitors')
  await expect(page.getByRole('link', { name: t.competitors.title, exact: true })).toHaveAttribute(
    'href',
    `/${info.project.name}/app/competitors`
  )
  await expect(page.locator('main tbody tr')).toHaveCount(4)
  await page.getByRole('searchbox').fill('gam')
  await page.getByRole('search').getByRole('button').click()
  await expect(page.locator('main tbody tr')).toHaveCount(1)
  await expect(page.locator('tfoot')).toHaveCount(0)
  await page.getByRole('searchbox').fill('zzz')
  await page.getByRole('search').getByRole('button').click()
  await page.getByRole('link', { name: t.competitors.showAll }).click()
  await expect(page.locator('main tbody tr')).toHaveCount(4)

  // The searches loaded the page anew; the button works once React has it.
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )
  await page.getByRole('button', { name: t.competitor.add }).click()
  const form = page.getByRole('dialog')
  await form.getByRole('button', { name: t.competitor.save }).click()
  await expect(form.getByLabel(t.competitor.name)).toHaveAttribute('aria-invalid', 'true')
  await form.getByLabel(t.competitor.name).fill('Zeta')
  await form.getByLabel(t.competitor.website).fill('not an address')
  await form.getByRole('button', { name: t.competitor.save }).click()
  await expect(form.getByLabel(t.competitor.website)).toHaveAttribute('aria-invalid', 'true')
  await expect(form).toContainText(t.fieldErrors.website.invalid)
  await form.getByLabel(t.competitor.website).fill('zeta.example')
  await form.getByRole('button', { name: t.competitor.save }).click()
  await expect(form).toHaveCount(0, { timeout: 15_000 })
  const waiting = page.getByRole('region', { name: t.competitors.waiting })
  await expect(waiting.getByRole('listitem')).toContainText(['Zeta'])
  await expect(waiting).toContainText(t.state.awaiting)
  // It counts nowhere until someone approves it.
  await expect(page.locator('main tbody tr')).toHaveCount(4)
})

test('a Viewer reads the competitors and is offered no form', async ({ page }, info) => {
  const t = words(info).Records
  await open(page, info, '/app/competitors', 'viewer')
  await expect(page.locator('main tbody tr')).toHaveCount(4)
  await expect(page.getByRole('button', { name: t.competitor.add })).toHaveCount(0)
})

test('a page that breaks says so, keeps the navigation and loads again', async ({ page }, info) => {
  const t = words(info).Records.page
  await open(page, info, '/app/competitors', 'garbled')
  await expect(title(page)).toHaveText(t.failed)
  await expect(main(page).getByRole('alert')).toContainText(t.failedText)
  await expect(main(page)).toContainText(t.code.replace('<code></code>', '').trim())
  // What broke is for the log, not for the visitor.
  await expect(main(page)).not.toContainText('undefined')
  await expect(page.getByRole('navigation').first()).toBeVisible()

  await page
    .context()
    .addCookies([
      { name: 'active-tenant', value: `analyst-${randomUUID()}`, url: info.project.use.baseURL! }
    ])
  await main(page).getByRole('button', { name: t.again }).click()
  await expect(title(page)).toHaveText(words(info).Records.competitors.title)
})

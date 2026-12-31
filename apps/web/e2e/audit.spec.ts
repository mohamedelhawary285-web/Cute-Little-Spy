import { randomUUID } from 'node:crypto'
import { readFile } from 'node:fs/promises'

import { expect as baseExpect, test, type Page, type TestInfo } from '@playwright/test'

import {
  asked,
  csvIds,
  days,
  ENTRIES,
  entries,
  kind,
  link,
  listed,
  mend,
  show,
  tabTo,
  TEXT
} from './audit-page'
import { isAccessible, overflow } from './invitations-page'

/**
 * The activity log (spec 002 T090; US8, FR-043, FR-044), against the stand-in
 * API (`mock-audit.mjs`). The words are those approved in T089.
 */

/**
 * `next dev` draws one page at a time: with five tests at once, older entries
 * took 4 to 5 seconds instead of 0.9. What is expected stays the same.
 */
const expect = baseExpect.configure({ timeout: 20_000 })
test.describe.configure({ timeout: 120_000 })

const PATH = '/app/admin/audit'
const DOWNLOAD = `${PATH}/download`
const MOCK = 'http://127.0.0.1:4010'

const WORDS = {
  en: {
    title: 'Activity log',
    administration: 'Administration',
    notFound: 'This page does not exist'
  },
  ar: { title: 'سجل النشاط', administration: 'الإدارة', notFound: 'هذه الصفحة غير موجودة' }
}
const localeOf = (info: TestInfo) => info.project.name as 'en' | 'ar'
const words = (info: TestInfo) => WORDS[localeOf(info)]
const heading = (page: Page, name: string) => page.getByRole('heading', { level: 1, name })

/** A team of its own, whose first word says who is asking (`mock-admin.mjs`). */
async function signIn(page: Page, info: TestInfo, mode: string) {
  const tenant = `${mode}-${randomUUID()}`
  await page
    .context()
    .addCookies([{ name: 'active-tenant', value: tenant, url: info.project.use.baseURL! }])
  return tenant
}

async function open(page: Page, info: TestInfo, mode: string, query = '') {
  const tenant = await signIn(page, info, mode)
  const response = await page.goto(`/${localeOf(info)}${PATH}${query}`)
  // The app's own page or its own "not found", not the framework's.
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  return { tenant, status: response!.status() }
}

// ---------------------------------------------------------------------------
// Who may open it (Claude Code's part: role checks)
// ---------------------------------------------------------------------------

for (const role of ['owner', 'admin']) {
  test(`opens and downloads for ${role}, from the Administration group`, async ({ page }, info) => {
    const t = words(info)
    const { status } = await open(page, info, role)
    expect(status).toBe(200)
    await expect(heading(page, t.title)).toBeVisible()
    const nav = page.getByRole('navigation')
    await expect(nav.getByRole('link', { name: t.title, exact: true })).toHaveAttribute(
      'aria-current',
      'page'
    )
    const file = await page.request.get(`/${localeOf(info)}${DOWNLOAD}`)
    expect(file.status()).toBe(200)
    expect(file.headers()['content-type']).toContain('text/csv')
  })
}

for (const role of ['analyst', 'viewer', 'supervisor']) {
  test(`is "not found" for ${role}, sends no entry, and the API refuses`, async ({
    page
  }, info) => {
    const t = words(info)
    const { tenant, status } = await open(page, info, role)
    expect(status).toBe(404)
    await expect(heading(page, t.notFound)).toBeVisible()
    expect(await page.content()).not.toContain('Sentinel')
    await expect(
      page.getByRole('navigation').getByRole('link', { name: t.title, exact: true })
    ).toHaveCount(0)
    // The server refuses the log itself, not only the page.
    const log = await page.request.get(`${MOCK}/audit-log`, { headers: { 'x-tenant-id': tenant } })
    expect(log.status()).toBe(403)
  })

  test(`the download checks the role again and refuses ${role}`, async ({ page }, info) => {
    await signIn(page, info, role)
    const file = await page.request.get(`/${localeOf(info)}${DOWNLOAD}`)
    expect(file.status()).toBe(404)
    expect(file.headers()['content-disposition'] ?? '').not.toContain('attachment')
    expect(await file.text()).not.toContain('Sentinel')
  })
}

// ---------------------------------------------------------------------------
// The journeys (the QA role's part)
// ---------------------------------------------------------------------------

const text = (info: TestInfo) => TEXT[localeOf(info)]
const DESKTOP = { width: 1280, height: 860 }
const TABLET = { width: 820, height: 1180 }
const PHONE = { width: 390, height: 844 }
/** The mock's page: smaller than the API's. */
const PAGE = 20

test('says who did what and when, newest first by day, at every width', async ({ page }, info) => {
  const t = text(info)
  const expected = ENTRIES[localeOf(info)]
  for (const [size, name] of [
    [DESKTOP, 'desktop'],
    [TABLET, 'tablet'],
    [PHONE, 'phone']
  ] as const) {
    await page.setViewportSize(size)
    await open(page, info, 'owner-tree')
    await expect(entries(page), name).toHaveCount(PAGE)
    for (const [index, parts] of expected.entries()) {
      for (const part of parts) await expect(entries(page).nth(index), name).toContainText(part)
    }
    // Two erased people are two people.
    await expect(entries(page).filter({ hasText: t.erased })).toHaveCount(2)
    await expect(days(page), name).toHaveText(t.days)
    const read = await page.getByRole('main').innerText()
    const places = [t.days[0], '14:05', '09:30', t.days[1], '17:22', '00:00', t.days[2], '23:59']
    const found = places.map((place) => read.indexOf(place!))
    expect(found, name).toEqual([...found].sort((a, b) => a - b))
    expect(found, name).not.toContain(-1)
    // One version at a time, also for a screen reader.
    await expect(page.getByRole('main').getByRole('table')).toHaveCount(name === 'desktop' ? 1 : 0)
    expect(await overflow(page), name).toBe(0)
  }
  await expect(page.getByText(t.intro)).toBeVisible()
})

test('calls the days of the team today and yesterday', async ({ page }, info) => {
  const t = text(info)
  // Again from the start if midnight passed between the entries and the page.
  await expect(async () => {
    await open(page, info, 'owner-fresh')
    await expect(days(page)).toHaveText([t.today, t.yesterday])
    await expect(entries(page).first()).toContainText('00:00')
    await expect(entries(page).last()).toContainText('23:59')
  }).toPass()
})

test('filters by kind and period, and keeps the choice in the address', async ({ page }, info) => {
  const t = text(info)
  await open(page, info, 'owner-tree')
  await expect(entries(page)).toHaveCount(PAGE)
  const groups = kind(page, t).locator('optgroup')
  expect(
    await groups.evaluateAll((all) => all.map((g) => (g as HTMLOptGroupElement).label))
  ).toEqual(t.groups)
  await expect(kind(page, t).getByRole('option', { name: t.signedIn, exact: true })).toHaveCount(0)

  // Both entries of this kind are a second apart, on two days: "To" is included.
  await show(page, t, { kind: t.addedRecord, from: '2026-11-19', to: '2026-11-19' })
  const onlyLate = async () => {
    await expect(entries(page)).toHaveCount(1)
    await expect(entries(page)).toContainText('23:59')
    await expect(kind(page, t).locator('option:checked')).toHaveText(t.addedRecord)
    await expect(page.getByLabel(t.from, { exact: true })).toHaveValue('2026-11-19')
    await expect(page.getByLabel(t.to, { exact: true })).toHaveValue('2026-11-19')
    expect(Object.fromEntries(new URL(page.url()).searchParams)).toMatchObject({
      action: 'market_data.created',
      from: '2026-11-19',
      to: '2026-11-19'
    })
  }
  await onlyLate()
  await page.reload()
  await onlyLate()

  await show(page, t, { from: '2026-11-20', to: '2026-11-20' })
  await expect(entries(page)).toHaveCount(1)
  await expect(entries(page)).toContainText('00:00')

  await link(page, t.everything).first().click()
  await expect(entries(page)).toHaveCount(PAGE)
  expect(new URL(page.url()).search).toBe('')
  await expect(link(page, t.everything)).toHaveCount(0)
})

test.describe('without JavaScript', () => {
  test.use({ javaScriptEnabled: false })
  test('the filter still works', async ({ page }, info) => {
    const t = text(info)
    await open(page, info, 'owner-tree')
    await show(page, t, { kind: t.addedRecord, from: '2026-11-19', to: '2026-11-19' })
    await expect(page).toHaveURL(/action=market_data\.created/)
    await expect(page.getByLabel(t.from, { exact: true })).toHaveValue('2026-11-19')
    // In the answer. A list that streams in is only put in its place by a script.
    await expect(page.locator('body')).toContainText('23:59')
    await expect(page.locator('body')).not.toContainText('14:05')
  })
})

test('a period the wrong way round is explained at both dates', async ({ page }, info) => {
  const t = text(info)
  const query = '?action=review.rejected&from=2026-11-21&to=2026-11-01'
  const { tenant } = await open(page, info, 'owner-tree', query)
  for (const [name, value] of [
    [t.from, '2026-11-21'],
    [t.to, '2026-11-01']
  ] as const) {
    const day = page.getByLabel(name, { exact: true })
    await expect(day).toHaveValue(value)
    await expect(day).toHaveAttribute('aria-invalid', 'true')
    await expect(day).toHaveAccessibleDescription(t.period)
  }
  await expect(page.getByText(t.period)).toBeVisible()
  await expect(entries(page)).toHaveCount(0)
  await expect(link(page, t.download)).toHaveCount(0)

  // The download refuses it too, and leads back here.
  const url = `/${localeOf(info)}${DOWNLOAD}${query}`
  const file = await page.request.get(url, { maxRedirects: 0 })
  expect(file.status()).toBe(303)
  const back = new URL(file.headers().location!, info.project.use.baseURL)
  expect(back.pathname).toBe(`/${localeOf(info)}${PATH}`)
  expect(back.search).toBe(query)
  expect(await asked(page, tenant)).toEqual([])

  await show(page, t, { from: '2026-11-01', to: '2026-11-21' })
  await expect(entries(page)).toHaveCount(1)
  await expect(page.getByText(t.period)).toHaveCount(0)
  await expect(page.getByLabel(t.from, { exact: true })).not.toHaveAttribute('aria-invalid', 'true')
})

test('shows older entries, and keeps the others when they do not load', async ({ page }, info) => {
  const t = text(info)
  const { tenant } = await open(page, info, 'owner-tree-short')
  await expect(entries(page)).toHaveCount(PAGE)
  await link(page, t.older).click()
  await expect(page.getByText(t.olderBroken)).toBeVisible()
  await expect(entries(page)).toHaveCount(PAGE)
  await expect(page.getByText(t.broken)).toHaveCount(0)

  await mend(page, tenant)
  await link(page, t.again).click()
  await expect(entries(page)).toHaveCount(2 * PAGE)
  await expect(page.getByText(t.olderBroken)).toHaveCount(0)
  await link(page, t.older).click()
  await expect(entries(page)).toHaveCount(50)
  await expect(entries(page).last()).toContainText('12:26')
  await expect(link(page, t.older)).toHaveCount(0)
})

test('says so when there is nothing to show', async ({ page }, info) => {
  const t = text(info)
  await open(page, info, 'owner-tree', '?action=review.reopened')
  await expect(page.getByRole('heading', { name: t.none })).toBeVisible()
  await expect(page.getByText(t.noneText)).toBeVisible()
  await expect(page.getByText(t.empty)).toHaveCount(0)
  await link(page, t.everything).first().click()
  await expect(entries(page)).toHaveCount(PAGE)

  await open(page, info, 'owner-quiet')
  await expect(page.getByRole('heading', { name: t.empty })).toBeVisible()
  await expect(page.getByText(t.emptyText)).toBeVisible()
  await expect(entries(page)).toHaveCount(0)
})

test('says that it is loading, or that it did not load', async ({ page }, info) => {
  const t = text(info)
  const held = await signIn(page, info, 'owner-tree-held')
  await page.goto(`/${localeOf(info)}${PATH}`, { waitUntil: 'commit' })
  await expect(page.getByText(t.loading).or(page.getByLabel(t.loading)).first()).toBeAttached()
  await expect(entries(page)).toHaveCount(0)
  await mend(page, held)
  await expect(entries(page)).toHaveCount(PAGE)

  const { tenant } = await open(page, info, 'owner-tree-unread')
  await expect(page.getByRole('heading', { name: t.broken })).toBeVisible()
  await expect(page.getByText(t.brokenText)).toBeVisible()
  await expect(page.getByText(t.empty)).toHaveCount(0)
  await mend(page, tenant)
  await link(page, t.again).click()
  await expect(entries(page)).toHaveCount(PAGE)

  // Only the regions did not load: the log is still worth reading.
  await open(page, info, 'owner-broken')
  await expect(entries(page)).toHaveCount(PAGE)
  await expect(entries(page).first()).toContainText('Sentinel Analyst')
  // It cannot know whether a region is gone, so it gives the short code instead.
  await expect(entries(page).nth(5)).toContainText('eeeeeeee')
  await expect(entries(page).nth(7)).toContainText('ffffffff')
  await expect(entries(page).filter({ hasText: t.regionGone })).toHaveCount(0)
})

test('downloads exactly what the filter shows, over all its pages', async ({ page }, info) => {
  const t = text(info)
  for (const [query, count] of [
    ['?action=invitation.created', 35],
    ['?from=2026-10-05&to=2026-11-21', 44]
  ] as const) {
    const { tenant } = await open(page, info, 'owner-tree', query)
    await expect(entries(page)).toHaveCount(PAGE)
    // Chosen, but not applied: it changes nothing in the file.
    await kind(page, t).selectOption({ label: t.addedRecord })
    const coming = page.waitForEvent('download')
    await link(page, t.download).click()
    const download = await coming
    expect(download.suggestedFilename()).toMatch(/\.csv$/)
    const file = await readFile(await download.path())

    // Excel reads Arabic only with the mark at the start.
    expect([...file.subarray(0, 3)]).toEqual([0xef, 0xbb, 0xbf])
    const [filter] = (await asked(page, tenant)).filter((one) => one.format === 'csv')
    const { ids, raw } = await listed(page, tenant, filter!)
    expect(ids).toHaveLength(count)
    expect(csvIds(file.toString('utf8'))).toEqual(ids)
    expect(file.equals(raw)).toBe(true)
    if (query.includes('from')) expect(file.toString('utf8')).toContain('الصورة لمنتج آخر.')
  }
})

test('a file that cannot be made leads back to the same filter', async ({ page }, info) => {
  const t = text(info)
  await open(page, info, 'owner-tree-nofile', '?action=review.rejected&from=2026-11-01')
  await link(page, t.download).click()
  await expect(page.getByRole('alert').filter({ hasText: t.noFile })).toBeVisible()
  expect(Object.fromEntries(new URL(page.url()).searchParams)).toEqual({
    action: 'review.rejected',
    from: '2026-11-01',
    download: 'failed'
  })
  await expect(entries(page)).toHaveCount(1)
  await expect(link(page, t.download)).toBeVisible()
})

test('works with the keyboard alone', async ({ page }, info) => {
  const t = text(info)
  await open(page, info, 'owner-tree')
  await expect(entries(page)).toHaveCount(PAGE)
  await tabTo(page, kind(page, t))
  // The first kind after "Everything".
  await page.keyboard.press('ArrowDown')
  await tabTo(page, page.getByRole('button', { name: t.show, exact: true }))
  await page.keyboard.press('Enter')
  await expect(entries(page)).toHaveCount(1)
  await expect(entries(page)).toContainText(ENTRIES[localeOf(info)][0]![2]!)
  await tabTo(page, link(page, t.everything).first())
  await page.keyboard.press('Enter')
  await expect(entries(page)).toHaveCount(PAGE)
  await tabTo(page, link(page, t.older))
  await page.keyboard.press('Enter')
  await expect(entries(page)).toHaveCount(2 * PAGE)
})

for (const size of [DESKTOP, PHONE]) {
  test(`has no serious fault in either theme at ${size.width}`, async ({ page }, info) => {
    const t = text(info)
    await page.setViewportSize(size)
    await open(page, info, 'owner-tree')
    await expect(entries(page)).toHaveCount(PAGE)
    await isAccessible(page, 'the list')
    await open(page, info, 'owner-tree', '?from=2026-11-21&to=2026-11-01&download=failed')
    await expect(page.getByText(t.period)).toBeVisible()
    await isAccessible(page, 'a wrong period')
    expect(await overflow(page)).toBe(0)
    await open(page, info, 'owner-tree', '?action=review.reopened')
    await expect(page.getByRole('heading', { name: t.none })).toBeVisible()
    await isAccessible(page, 'no match')
    expect(await overflow(page)).toBe(0)
  })
}

import { randomUUID } from 'node:crypto'

import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page, type TestInfo } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }

/**
 * Spec 015 US12, scenarios 1-6 and SC-016 (T097), in both languages.
 *
 * Each test signs in to a tenant of its own, which the mock API fills from one
 * seed (e2e/mock-records.mjs), so the tests that save something stay apart.
 */

const LIST = '/app/competitors/22222222-2222-2222-2222-222222222222/products'
const BEANS = `${LIST}/aaaaaaaa-0000-4000-8000-000000000001`
const MUG = `${LIST}/aaaaaaaa-0000-4000-8000-000000000005`

const words = (info: TestInfo) => (info.project.name === 'ar' ? ar : en).Records

async function open(page: Page, info: TestInfo, path: string, mode = 'analyst') {
  const url = info.project.use.baseURL!
  await page
    .context()
    .addCookies([{ name: 'active-tenant', value: `${mode}-${randomUUID()}`, url }])
  await page.goto(`/${info.project.name}${path}`)
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )
}
const rowOf = (page: Page, name: string) => page.getByRole('row').filter({ hasText: name })

test('sc.1: the list shows the price now, its change and since when', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, LIST)
  const row = rowOf(page, 'Arabica beans')
  await expect(row).toContainText('SAR 44.00')
  await expect(row).toContainText(`${t.change.up} 5.00`)
  await expect(row).toContainText('12.8%')
  await expect(row).toContainText('2026')
  await expect(rowOf(page, 'Cold brew')).toContainText(`${t.change.down} 1.50`)
})

test('sc.2 and 3: one price has no change, and no price is never a zero', async ({
  page
}, info) => {
  const t = words(info)
  await open(page, info, LIST)
  await expect(rowOf(page, 'Date cookies')).toContainText(t.change.first)
  const none = rowOf(page, 'Drip bags')
  await expect(none).toContainText(t.noPrice)
  await expect(none).not.toContainText(/\d/)
})

test('sc.4 and SC-016: a price is added from the list, in one form, without leaving it', async ({
  page
}, info) => {
  const t = words(info)
  await open(page, info, LIST)
  const row = rowOf(page, 'Arabica beans')
  await expect(row.getByText(t.state.awaiting)).toHaveCount(0)

  await row.getByRole('button').click()
  const form = page.getByRole('dialog')
  await form.getByLabel(t.price.amount, { exact: true }).fill('46')
  await form.getByLabel(t.price.seen).selectOption('store_visit')
  await form.getByRole('button', { name: t.price.save }).click()

  await expect(form).toHaveCount(0)
  await expect(row.getByRole('status')).toHaveText(t.price.saved)
  await expect(row.getByText(t.state.awaiting, { exact: true })).toBeVisible()
  await expect(row).toContainText('SAR 44.00')
  await expect(row).not.toContainText('46.00')
  await expect(page).toHaveURL(new RegExp(`${LIST}$`))
  await expect(row.getByRole('button')).toBeFocused()

  await row.getByRole('link').click()
  const waiting = page.getByRole('region', { name: t.history.waiting })
  await expect(waiting).toContainText('SAR 46.00')
  // Someone is reviewing it, so it cannot be changed.
  await expect(waiting.getByRole('button')).toHaveCount(0)
})

test('an amount that cannot be read is explained and nothing is lost', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, LIST)
  await rowOf(page, 'Drip bags').getByRole('button').click()
  const form = page.getByRole('dialog')
  const amount = form.getByLabel(t.price.amount, { exact: true })
  await amount.fill('12,5')
  await form.getByLabel(t.price.note).fill('Olaya')
  await form.getByRole('button', { name: t.price.save }).click()
  await expect(form.getByText(t.fieldErrors.amount.invalid)).toBeVisible()
  await expect(amount).toBeFocused()
  await expect(amount).toHaveValue('12,5')
  await expect(form.getByLabel(t.price.note)).toHaveValue('Olaya')

  const results = await new AxeBuilder({ page }).include('dialog').analyze()
  expect(results.violations.filter((v) => /serious|critical/.test(v.impact ?? ''))).toEqual([])
})

test('a price that was saved but not sent says so, and can be sent later', async ({
  page
}, info) => {
  const t = words(info)
  await open(page, info, BEANS, 'unsent')
  await page.getByRole('button', { name: t.price.add }).click()
  const form = page.getByRole('dialog')
  await form.getByLabel(t.price.amount, { exact: true }).fill('46')
  await form.getByRole('button', { name: t.price.save }).click()
  await expect(page.getByText(t.price.savedNotSent)).toBeVisible()
  const waiting = page.getByRole('region', { name: t.history.waiting })
  await expect(waiting.getByText(t.state.draft)).toBeVisible()
  await waiting.getByRole('button', { name: t.remove }).click()
  await page.getByRole('dialog').getByRole('button', { name: t.price.remove }).click()
  await expect(waiting).toHaveCount(0)
})

test('sc.5: two currencies show both amounts and no change', async ({ page }, info) => {
  await open(page, info, LIST)
  const row = rowOf(page, 'Travel mug')
  await expect(row).toContainText('SAR 69.00')
  await expect(row).toContainText('USD 20.00')
  await expect(row).not.toContainText('%')

  await open(page, info, MUG)
  const t = words(info)
  await expect(page.locator('figure')).toContainText(
    t.history.noteMixed.replace('{currency}', 'SAR')
  )
  await expect(page.getByRole('table', { name: t.history.table })).toContainText('USD 20.00')
})

test('sc.6: a Viewer sees approved records and nothing to change them', async ({ page }, info) => {
  await open(page, info, LIST, 'viewer')
  await expect(rowOf(page, 'Arabica beans')).toContainText('SAR 44.00')
  await expect(page.getByRole('table').getByRole('button')).toHaveCount(0)
  await expect(page.getByRole('button', { name: words(info).product.add })).toHaveCount(0)
  await open(page, info, BEANS, 'viewer')
  // The one button left opens its picture.
  await expect(page.locator('main').getByRole('button')).toHaveText([words(info).pictures.open])
})

test('the product page has every price, newest first, and the same values in the chart', async ({
  page
}, info) => {
  const t = words(info)
  await open(page, info, BEANS)
  const rows = page.getByRole('table', { name: t.history.table }).getByRole('row')
  await expect(rows.nth(1)).toContainText('SAR 44.00')
  await expect(rows.nth(1)).toContainText(t.source.website)
  await expect(rows.nth(2)).toContainText('SAR 39.00')
  await expect(rows.nth(2)).toContainText(t.change.first)
  const chart = page.locator('figure')
  await expect(chart.locator('.recharts-line-dots circle')).toHaveCount(2)
  await expect(chart.getByText('39.00', { exact: true })).toBeVisible()
  await expect(chart.getByText('44.00', { exact: true })).toBeVisible()
})

test('a product is added, and a code that is taken is explained', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, LIST, 'empty')
  await expect(page.getByRole('heading', { name: t.list.empty })).toBeVisible()
  const add = page.getByRole('button', { name: t.product.add })
  await add.click()
  const form = page.getByRole('dialog')
  await form.getByLabel(t.product.name).fill('Espresso')
  await form.getByLabel(t.product.sku).fill('E-1')
  await form.getByRole('button', { name: t.product.save }).click()
  await expect(rowOf(page, 'Espresso').getByText(t.state.awaiting)).toBeVisible()

  await add.click()
  await form.getByLabel(t.product.name).fill('Espresso again')
  await form.getByLabel(t.product.sku).fill('E-1')
  await form.getByRole('button', { name: t.product.save }).click()
  await expect(form.getByText(t.fieldErrors.sku.taken)).toBeVisible()
})

test('the filters narrow the list and say when nothing matches', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, LIST)
  await page.getByLabel(t.list.change).selectOption('down')
  await page.getByRole('button', { name: t.list.show, exact: true }).click()
  await expect(page).toHaveURL(/change=down/)
  await expect(rowOf(page, 'Cold brew')).toBeVisible()
  await expect(rowOf(page, 'Arabica beans')).toHaveCount(0)
  await page.getByLabel(t.list.find).fill('beans')
  await page.getByRole('button', { name: t.list.show, exact: true }).click()
  await expect(page.getByRole('heading', { name: t.list.noMatch })).toBeVisible()
  await page.getByRole('link', { name: t.list.showAll }).click()
  await expect(rowOf(page, 'Arabica beans')).toBeVisible()
})

test('a list that cannot be opened says why', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, LIST, 'broken')
  await expect(page.getByRole('heading', { name: t.page.failed })).toBeVisible()
  await expect(page.getByRole('link', { name: t.page.again })).toBeVisible()
  await open(page, info, LIST, 'forbidden')
  await expect(page.getByRole('heading', { name: t.page.forbidden })).toBeVisible()
  await open(page, info, `${LIST}/aaaaaaaa-0000-4000-8000-000000000009`)
  await expect(page.getByRole('heading', { name: t.page.notFound })).toBeVisible()
})

test('a phone has the menu, the company switch and no sideways scrolling', async ({
  page
}, info) => {
  const shell = (info.project.name === 'ar' ? ar : en).Shell
  await page.setViewportSize({ width: 390, height: 844 })
  await open(page, info, LIST)
  const overflow = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(await overflow()).toBeLessThanOrEqual(0)

  await page.getByText(shell.menu, { exact: true }).click()
  await page.getByRole('navigation', { name: shell.main }).getByText('Gamma').click()
  await expect(page).toHaveURL(/33333333/)
  await expect(page.getByRole('navigation', { name: shell.main })).toBeHidden()

  await page.getByText(shell.switchCompany).locator('..').click()
  await page.locator('details[open]').getByText('Beta').click()
  await expect(page).toHaveURL(new RegExp(LIST))
  await rowOf(page, 'Arabica beans').getByRole('link').click()
  await expect(page.locator('.recharts-line-dots circle')).toHaveCount(2)
  expect(await overflow()).toBeLessThanOrEqual(0)
})

import { randomUUID } from 'node:crypto'

import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page, type TestInfo } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }

/**
 * Spec 015 US13, scenarios 1-4 and V26 (T109), in both languages. Scenario 5,
 * another tenant's picture, is the storage's own decision: pgTAP file 535 and
 * the API's integration tests hold it.
 */

const BETA = '/app/competitors/22222222-2222-2222-2222-222222222222'
const LIST = `${BETA}/branches`
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==',
  'base64'
)
const file = (name: string, buffer: Buffer) => ({ name, mimeType: 'image/png', buffer })

const words = (info: TestInfo) => (info.project.name === 'ar' ? ar : en).Records

async function open(page: Page, info: TestInfo, path = LIST, mode = 'analyst') {
  const url = info.project.use.baseURL!
  await page
    .context()
    .addCookies([{ name: 'active-tenant', value: `${mode}-${randomUUID()}`, url }])
  await page.goto(`/${info.project.name}${path}`)
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )
}
const drawn = (page: Page) =>
  expect(page.locator('main [data-map]').first()).toHaveAttribute('data-map', 'drawn', {
    timeout: 15_000
  })
const row = (page: Page, info: TestInfo, name: string) =>
  page
    .getByRole('list', { name: words(info).branches.list, exact: true })
    .getByRole('listitem')
    .filter({ hasText: name })
const inside = (page: Page) => page.locator('section[aria-labelledby=inside]')

test('sc.1 and V26: the map numbers the branches like the list, and asks only our own addresses', async ({
  page
}, info) => {
  const asked = new Set<string>()
  page.on('request', (request) => {
    if (/^https?:/.test(request.url())) asked.add(new URL(request.url()).origin)
  })
  await open(page, info)
  await drawn(page)
  const map = page.locator('main [data-map]')
  await expect(map.getByRole('button', { name: '1. Olaya' })).toBeVisible()
  await expect(map.getByRole('img', { name: /Kingdom Centre/ })).toBeVisible()
  await expect(row(page, info, 'Olaya')).toContainText('1')
  await expect(row(page, info, 'Olaya')).toContainText('0.3')

  // Move and zoom, so more of the street file is read.
  await page.getByRole('button', { name: words(info).map.zoomIn }).click()
  await page.getByRole('button', { name: words(info).map.zoomOut }).click()
  await page.waitForLoadState('networkidle')
  expect([...asked].sort()).toEqual(['http://127.0.0.1:4010', info.project.use.baseURL].sort())
  // Nothing went wrong with the streets.
  await expect(page.getByText(words(info).map.noStreets)).toHaveCount(0)
})

test('a page may not load anything from another address', async ({ page }, info) => {
  await open(page, info)
  const outcome = await page.evaluate(async () => {
    const blocked: string[] = []
    document.addEventListener('securitypolicyviolation', (e) => blocked.push(e.effectiveDirective))
    await fetch('https://tiles.example/x').catch(() => null)
    await new Promise((done) => {
      const image = new Image()
      image.onerror = image.onload = done
      image.src = 'https://pictures.example/x.png'
    })
    return blocked
  })
  expect(outcome).toEqual(['connect-src', 'img-src'])
})

test('sc.2: a branch without a location is in the list, counted, and gets one', async ({
  page
}, info) => {
  const t = words(info)
  await open(page, info)
  const rawdah = row(page, info, 'Al Rawdah')
  await expect(page.locator('main')).toContainText(
    info.project.name === 'ar' ? 'Al Rawdah ليس على الخريطة' : 'Al Rawdah is not on the map'
  )
  await rawdah.getByRole('button', { name: t.branch.setLocation }).click()
  const form = page.getByRole('dialog')
  await expect(form.locator('[data-map]')).toHaveAttribute('data-map', 'drawn', { timeout: 15_000 })
  await form.locator('canvas').click({ position: { x: 170, y: 150 } })
  await expect(form.getByText(/24\.\d{5}, 46\.\d{5}/)).toBeVisible()
  await form.getByRole('button', { name: t.branch.save }).click()
  await expect(form).toHaveCount(0)
  // Changed after approval, so it is reviewed again; it now has a place.
  await expect(rawdah.getByText(t.state.awaiting)).toBeVisible()
  await expect(page.locator('main')).not.toContainText(t.branches.noLocation)
})

test('sc.3: a chosen branch shows its pictures, newest first', async ({ page }, info) => {
  await open(page, info)
  const figures = inside(page).getByRole('figure')
  await expect(figures).toHaveText([
    /^.*Storefront/,
    /Coffee shelf/,
    /Price board/,
    /Window poster/
  ])
  await expect(figures.first()).toContainText('2026')
  await figures.first().getByRole('button').first().click()
  await expect(page.getByRole('dialog', { name: 'Storefront' })).toBeVisible()
  await page.keyboard.press('Escape')

  // From the map as well as from the list.
  await drawn(page)
  await page.locator('main [data-map]').getByRole('button', { name: '3. Tahlia' }).click()
  await expect(page).toHaveURL(/branch=bbbbbbbb/)
  await expect(inside(page).getByRole('figure')).toHaveText([/Entrance/])
  await row(page, info, 'Al Malqa').getByRole('link').click()
  await expect(inside(page)).toContainText(words(info).pictures.noneEditor)
})

test('sc.4: a refused file gives its reason and the others continue', async ({ page }, info) => {
  const t = words(info).pictures
  await open(page, info)
  await inside(page).getByRole('button', { name: t.add }).click()
  const form = page.getByRole('dialog')
  await form.locator('input[type=file]').setInputFiles([
    file('good.png', PNG),
    file('notes.png', Buffer.from('these are only words')),
    // Over the 1 MB a server action takes, and over the 10 MB we do.
    file('huge.png', Buffer.concat([PNG, Buffer.alloc(11 * 1024 * 1024)])),
    file('large.png', Buffer.concat([PNG, Buffer.alloc(9 * 1024 * 1024)]))
  ])
  const texts = form.getByLabel(t.text)
  for (const [i, text] of ['Good', 'Words', 'Huge', 'Large'].entries()) {
    await texts.nth(i).fill(text)
  }
  await form.getByRole('button', { name: t.save }).click()
  await expect(form.getByText(t.refused.type)).toBeVisible({ timeout: 15_000 })
  await expect(form.getByText(t.refused.tooLarge)).toBeVisible()
  await expect(form.getByRole('listitem')).toHaveCount(2)
  await form.getByRole('button', { name: words(info).cancel }).click()

  const good = inside(page).getByRole('figure').filter({ hasText: 'Good' })
  await expect(good).toContainText(words(info).state.awaiting)
  await expect(inside(page).getByRole('figure').filter({ hasText: 'Large' })).toHaveCount(1)
  await expect(inside(page).getByRole('figure').filter({ hasText: 'Words' })).toHaveCount(0)
})

test('a branch is added with its place and a picture in one form', async ({ page }, info) => {
  const t = words(info)
  await open(page, info)
  await page.getByRole('button', { name: t.branch.add }).click()
  const form = page.getByRole('dialog')
  await form.getByRole('button', { name: t.branch.save }).click()
  await expect(form.getByLabel(t.branch.name)).toBeFocused()
  await form.getByLabel(t.branch.name).fill('Al Nakheel')
  // Without a mouse.
  await form.getByRole('button', { name: t.map.placeCentre }).press('Enter')
  await form.locator('input[type=file]').setInputFiles([file('door.png', PNG)])
  await form.getByLabel(t.pictures.text).fill('Door')
  await form.getByRole('button', { name: t.branch.save }).click()
  await expect(form).toHaveCount(0, { timeout: 15_000 })
  await expect(page.getByText(t.branch.saved)).toBeVisible()
  const added = row(page, info, 'Al Nakheel')
  await expect(added.getByText(t.state.awaiting)).toBeVisible()
  await added.getByRole('link').click()
  await expect(inside(page).getByRole('figure')).toHaveText([/Door/])
})

test('a product shows and takes pictures too', async ({ page }, info) => {
  const t = words(info).pictures
  await open(page, info, `${BETA}/products/aaaaaaaa-0000-4000-8000-000000000001`)
  const pictures = page.getByRole('region', { name: t.label })
  await expect(pictures.getByRole('figure')).toHaveText([/Bag of beans/])
  await pictures.getByRole('button', { name: t.add }).click()
  const form = page.getByRole('dialog')
  await form.locator('input[type=file]').setInputFiles([file('new.png', PNG)])
  await form.getByLabel(t.text).fill('New bag')
  await form.getByRole('button', { name: t.save }).click()
  await expect(form).toHaveCount(0, { timeout: 15_000 })
  await expect(pictures.getByRole('figure')).toHaveCount(2)
})

test('a Viewer sees approved branches and pictures, and no way to change them', async ({
  page
}, info) => {
  await open(page, info, LIST, 'viewer')
  await expect(row(page, info, 'Olaya')).toBeVisible()
  await expect(row(page, info, 'Diriyah')).toHaveCount(0)
  await expect(row(page, info, 'Al Rawdah')).toContainText(words(info).branches.noLocation)
  await expect(inside(page).getByRole('figure')).toHaveCount(3)
  await expect(
    page.locator('main').getByRole('button', { name: words(info).branch.add })
  ).toHaveCount(0)
  await expect(inside(page).getByRole('button', { name: words(info).pictures.add })).toHaveCount(0)
})

test('our own branches are solid and have no distance to ourselves', async ({ page }, info) => {
  await open(page, info, '/app/competitors/11111111-1111-1111-1111-111111111111/branches')
  await drawn(page)
  await expect(
    page.locator('main [data-map]').getByRole('button', { name: /Kingdom Centre/ })
  ).toBeVisible()
  await expect(page.locator('main')).not.toContainText(words(info).branches.noOwn)
})

for (const [mode, key] of [
  ['empty', 'branches.empty'],
  ['broken', 'page.failed'],
  ['forbidden', 'page.forbidden']
] as const) {
  test(`the ${mode} page says what happened and what to do`, async ({ page }, info) => {
    await open(page, info, LIST, mode)
    const [group, name] = key.split('.') as ['page', 'failed']
    await expect(page.getByRole('heading', { name: words(info)[group][name] })).toBeVisible()
  })
}

test('the pages fit a phone, and the forms pass the accessibility rules', async ({
  page
}, info) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await open(page, info)
  await drawn(page)
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth
    )
  ).toBeLessThanOrEqual(1)
  await page.getByRole('button', { name: words(info).branch.add }).click()
  await expect(page.getByRole('dialog').locator('[data-map]')).toHaveAttribute('data-map', 'drawn')
  const { violations } = await new AxeBuilder({ page }).include('dialog').analyze()
  expect(violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? ''))).toEqual([])
})

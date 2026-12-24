import { randomUUID } from 'node:crypto'

import { expect, test, type Page, type TestInfo } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }

/**
 * Spec 015 US2, scenarios 1-4, the filters of FR-071 and V30 (T035), in both
 * languages. That the API refuses a Field Supervisor is its own test
 * (test_campaign_records.py); here the page must not offer what is refused.
 */

const BETA = '/app/competitors/22222222-2222-2222-2222-222222222222'
const LIST = `${BETA}/campaigns`
const BEANS = `${BETA}/products/aaaaaaaa-0000-4000-8000-000000000001`

const all = (info: TestInfo) => (info.project.name === 'ar' ? ar : en)
const words = (info: TestInfo) => all(info).Records

async function open(page: Page, info: TestInfo, path = LIST, mode = 'analyst') {
  const url = info.project.use.baseURL!
  await page
    .context()
    .addCookies([{ name: 'active-tenant', value: `${mode}-${randomUUID()}`, url }])
  await page.goto(`/${info.project.name}${path}`)
  await ready(page)
}
const ready = (page: Page) =>
  page.waitForFunction(() => document.documentElement.getAttribute('data-hydrated') === 'true')
const row = (page: Page, info: TestInfo, name: string) =>
  page
    .getByRole('table', { name: words(info).campaigns.table, exact: true })
    .getByRole('row')
    .filter({ has: page.getByRole('rowheader', { name }) })
/** Today where the mock tenant is. */
const today = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Riyadh' })

test('sc.1 and sc.2: a campaign is in every month it touches, an open one in all later ones', async ({
  page
}, info) => {
  const t = words(info)
  await open(page, info, `${LIST}?period=2026-01`)
  await expect(row(page, info, 'New year beans')).toContainText(t.status.ended)
  await expect(row(page, info, 'Winter mornings')).toHaveCount(0)

  await page.getByLabel(t.campaigns.period).selectOption('2026-02')
  await page.getByRole('button', { name: t.campaigns.show }).click()
  await expect(page).toHaveURL(/period=2026-02/)
  await expect(row(page, info, 'New year beans')).toBeVisible()

  await page.goto(`/${info.project.name}${LIST}?period=2026-03`)
  await expect(page.getByRole('heading', { name: t.campaigns.noMatch })).toBeVisible()

  // Far after its first day the open campaign still counts, and says why.
  await page.goto(`/${info.project.name}${LIST}?period=2050`)
  const winter = row(page, info, 'Winter mornings')
  await expect(winter).toContainText(t.dates.sinceOpen.split('{day}')[1]!)
  await expect(winter).toContainText(t.status.running)
  await expect(row(page, info, 'New year beans')).toHaveCount(0)
})

test('sc.3: an offer leads to its product, and the product to the campaign', async ({
  page
}, info) => {
  const t = words(info)
  await open(page, info, `${LIST}?period=2026`)
  const campaign = row(page, info, 'New year beans')
  await expect(campaign).toContainText('20%')
  await campaign.getByRole('link', { name: 'Arabica beans 250 g' }).click()
  await expect(page).toHaveURL(new RegExp(`${BEANS}$`))

  const section = page.getByRole('region', { name: t.campaigns.onProduct })
  // The one with an offer on this product, though it ended before its first price ...
  const linked = section.getByRole('row').filter({ hasText: 'New year beans' })
  await expect(linked).toContainText('Beans week')
  // ... and the one that only ran while it was sold.
  const ran = section.getByRole('row').filter({ hasText: 'Winter mornings' })
  await expect(ran).toContainText(t.campaigns.noneHere)
  // One that nobody approved yet says so.
  const waiting = section.getByRole('row').filter({ hasText: 'Loyalty card' })
  await expect(waiting).toContainText(t.state.awaiting)
  await linked.getByRole('link', { name: 'New year beans' }).click()
  await expect(page).toHaveURL(/campaigns\?period=all#campaign-/)
  await expect(row(page, info, 'New year beans')).toBeFocused()
  await expect(row(page, info, 'New year beans')).toBeInViewport()
})

test('sc.4: an end before the start is refused with both days, then saved', async ({
  page
}, info) => {
  const t = words(info)
  await open(page, info)
  await page.getByRole('button', { name: t.campaign.add }).click()
  const form = page.getByRole('dialog')
  await form.getByLabel(t.campaign.name).fill('Last chance')
  await form.getByLabel(t.campaign.channel).fill('Radio')
  await form.getByLabel(t.dates.start).fill('2026-02-10')
  await form.getByLabel(t.dates.end).fill('2026-01-20')
  await form.getByRole('button', { name: t.campaign.save }).click()
  const end = form.getByLabel(t.dates.end)
  await expect(end).toHaveAttribute('aria-invalid', 'true')
  await expect(end).toBeFocused()
  await expect(end).toHaveAccessibleDescription(/20 .+10 /s)
  await expect(form.getByLabel(t.campaign.name)).toHaveValue('Last chance')

  // It ends today, and today still counts.
  await end.fill(today())
  await form.getByRole('button', { name: t.campaign.save }).click()
  await expect(form).toHaveCount(0)
  const saved = row(page, info, 'Last chance')
  await expect(saved).toContainText(t.state.awaiting)
  await expect(saved).toContainText(t.status.running)
})

test('FR-071: status and channel narrow the list, and the headline keeps its count', async ({
  page
}, info) => {
  const t = words(info)
  await open(page, info, `${LIST}?period=all`)
  const title = await page.getByRole('heading', { level: 1 }).innerText()
  // Three approved ones are drawn; the one awaiting review is only listed.
  // The one of 2099 is past the end of the line.
  await expect(page.locator('[data-timeline] li')).toHaveCount(2)
  await expect(row(page, info, 'Loyalty card')).toContainText(t.state.awaiting)

  await page.getByLabel(t.campaigns.status).selectOption('upcoming')
  await page.getByRole('button', { name: t.campaigns.show }).click()
  await expect(page).toHaveURL(/status=upcoming/)
  await expect(row(page, info, 'Founding day')).toContainText(t.status.upcoming)
  await expect(row(page, info, 'Winter mornings')).toHaveCount(0)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(title)

  await page.getByLabel(t.campaigns.status).selectOption('')
  await page.getByLabel(t.campaigns.channel).selectOption('Outdoor')
  await page.getByRole('button', { name: t.campaigns.show }).click()
  await expect(page).toHaveURL(/channel=Outdoor/)
  await expect(row(page, info, 'Winter mornings')).toBeVisible()
  await expect(row(page, info, 'Founding day')).toHaveCount(0)
})

test('an offer is added to a campaign', async ({ page }, info) => {
  const t = words(info)
  await open(page, info)
  const winter = row(page, info, 'Winter mornings')
  await winter.getByRole('button', { name: t.offer.add }).click()
  const form = page.getByRole('dialog')
  await form.getByRole('textbox', { name: t.offer.title }).fill('Six off')
  await form.getByLabel(t.offer.saving).selectOption('amount')
  await form.getByLabel(t.offer.amount, { exact: true }).fill('6')
  await form.getByLabel(t.offer.product, { exact: true }).selectOption({ index: 1 })
  await form.getByLabel(t.offer.area).selectOption({ index: 1 })
  await form.getByRole('button', { name: t.offer.save }).click()
  await expect(form).toHaveCount(0)
  await expect(winter).toContainText('6.00')
  await expect(winter).toContainText(t.state.awaiting)
  await expect(winter.getByRole('link', { name: 'Arabica beans 250 g' })).toBeVisible()
})

test('a campaign with an offer is not removed, and the form says why', async ({ page }, info) => {
  const t = words(info)
  // Nothing reaches review here, so what is added stays a draft one can remove.
  await open(page, info, LIST, 'unsent')
  const form = page.getByRole('dialog')
  await page.getByRole('button', { name: t.campaign.add }).click()
  await form.getByLabel(t.campaign.name).fill('Mistake')
  await form.getByLabel(t.campaign.channel).fill('Radio')
  await form.getByRole('button', { name: t.campaign.save }).click()
  const mistake = row(page, info, 'Mistake')
  await mistake.getByRole('button', { name: t.offer.add }).click()
  await form.getByRole('textbox', { name: t.offer.title }).fill('Free cup')
  await form.getByRole('button', { name: t.offer.save }).click()
  await expect(mistake).toContainText('Free cup')

  await mistake.getByRole('button', { name: `${t.remove} Mistake` }).click()
  await form.getByRole('button', { name: t.campaign.remove }).click()
  await expect(form.getByRole('alert')).toHaveText(t.errors.campaignInUse)
  await form.getByRole('button', { name: t.cancel }).click()
  await mistake.getByRole('button', { name: `${t.remove} Free cup` }).click()
  await form.getByRole('button', { name: t.offer.remove }).click()
  await expect(mistake).not.toContainText('Free cup')
  await mistake.getByRole('button', { name: `${t.remove} Mistake` }).click()
  await form.getByRole('button', { name: t.campaign.remove }).click()
  await expect(mistake).toHaveCount(0)
})

test('a Viewer sees what is approved and can change nothing', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, `${LIST}?period=all`, 'viewer')
  await expect(row(page, info, 'New year beans')).toBeVisible()
  await expect(row(page, info, 'Loyalty card')).toHaveCount(0)
  await expect(page.locator('main').getByRole('button')).toHaveText([t.campaigns.show])
})

test('V30: a Field Supervisor has no Campaigns tab and is refused at its address', async ({
  page
}, info) => {
  const shell = all(info).Shell
  const t = words(info)
  await open(page, info, `${BETA}/products`, 'supervisor')
  await expect(page.getByRole('link', { name: shell.tabs.branches }).first()).toBeVisible()
  await expect(page.getByRole('link', { name: shell.tabs.campaigns })).toHaveCount(0)

  await page.goto(`/${info.project.name}${LIST}`)
  await expect(page.getByRole('heading', { name: t.page.forbidden })).toBeVisible()
  await expect(page.locator('main')).not.toContainText('Winter mornings')

  // The product page works, without the part that would be refused.
  await page.goto(`/${info.project.name}${BEANS}`)
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Arabica beans')
  await expect(page.getByRole('heading', { name: t.campaigns.onProduct })).toHaveCount(0)
})

test('an empty company and a failed load each say what to do', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, LIST, 'empty')
  await expect(page.getByRole('heading', { name: t.campaigns.empty })).toBeVisible()
  await expect(page.getByRole('button', { name: t.campaign.add })).toBeVisible()
  await open(page, info, LIST, 'broken')
  await expect(page.getByRole('heading', { name: t.page.failed })).toBeVisible()
})

test('the time line follows the reading direction, with today across it', async ({
  page
}, info) => {
  await open(page, info)
  const line = page.locator('[data-timeline]')
  await expect(line).toHaveAttribute('aria-hidden', 'true')
  const bar = (await line.locator('li > span:last-child > span').first().boundingBox())!
  const track = (await line.locator('li > span:last-child').first().boundingBox())!
  // No known end: the bar reaches the end of the line, on the side text runs to.
  const gap =
    info.project.name === 'ar' ? bar.x - track.x : track.x + track.width - bar.x - bar.width
  expect(Math.abs(gap)).toBeLessThan(2)
  expect(bar.width).toBeLessThan(track.width)
})

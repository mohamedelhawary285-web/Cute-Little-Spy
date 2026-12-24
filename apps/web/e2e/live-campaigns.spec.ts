import { expect, test } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }

/**
 * LIVE campaigns and offers (spec 015 US2): both forms against the real API
 * and the local database, as the seeded Analyst. Run with `pnpm e2e:live`.
 *
 * It leaves one campaign with one offer awaiting review per run: an Analyst
 * cannot remove a record under review. `pnpm db:verify` clears them.
 */

test.skip(process.env.E2E_LIVE_API !== '1', 'live suite: run `pnpm e2e:live`')

test('an Analyst adds a campaign and an offer in it', async ({ page }, info) => {
  const t = (info.project.name === 'ar' ? ar : en).Records
  const name = `Live ${info.project.name} ${Date.now()}`
  await page.goto(
    `/${info.project.name}/app/competitors/${process.env.E2E_COMPETITOR_A_ID}/campaigns`
  )
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )

  const form = page.getByRole('dialog')
  await page.getByRole('button', { name: t.campaign.add }).first().click()
  await form.getByLabel(t.campaign.name).fill(name)
  await form.getByLabel(t.campaign.channel).fill('Radio')
  await form.getByLabel(t.campaign.spend).fill('1,250.5')
  const first = await form.getByLabel(t.dates.start).inputValue()
  // The API's own refusal is not needed: the form says it first.
  await form.getByLabel(t.dates.end).fill('2020-01-01')
  await form.getByRole('button', { name: t.campaign.save }).click()
  await expect(form.getByLabel(t.dates.end)).toHaveAttribute('aria-invalid', 'true')
  await form.getByLabel(t.dates.end).fill(first)
  await form.getByRole('button', { name: t.campaign.save }).click()
  await expect(form).toHaveCount(0, { timeout: 20_000 })

  // It starts and ends today, so it is running.
  const row = page.getByRole('row').filter({ hasText: name })
  await expect(row).toContainText(t.state.awaiting, { timeout: 15_000 })
  await expect(row).toContainText(t.status.running)
  await expect(row).toContainText('1,250.50')

  await row.getByRole('button', { name: t.offer.add }).click()
  await form.getByRole('textbox', { name: t.offer.title }).fill('Half price')
  await form.getByLabel(t.offer.saving).selectOption('percent')
  await form.getByLabel(t.offer.percent).fill('50')
  await form.getByLabel(t.offer.product, { exact: true }).selectOption({ index: 1 })
  await form.getByRole('button', { name: t.offer.save }).click()
  await expect(form).toHaveCount(0, { timeout: 20_000 })
  await expect(row).toContainText('50%', { timeout: 15_000 })
  // From the offer to its product, where the campaign is listed.
  await row.getByRole('link').first().click()
  const section = page.getByRole('region', { name: t.campaigns.onProduct })
  await expect(section.getByRole('row').filter({ hasText: name })).toContainText('Half price', {
    timeout: 15_000
  })
})

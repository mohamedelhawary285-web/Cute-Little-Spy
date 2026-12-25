import { expect, test } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }

/**
 * LIVE product pages (spec 015 US12): the forms against the real API and the
 * local database, as the seeded Analyst. Run with `pnpm e2e:live`.
 *
 * It leaves one product with one price awaiting review per run: an Analyst
 * cannot remove a record under review. `pnpm db:verify` clears them.
 */

test.skip(process.env.E2E_LIVE_API !== '1', 'live suite: run `pnpm e2e:live`')

test('an Analyst adds a product and a price, and both reach the review queue', async ({
  page
}, info) => {
  const t = (info.project.name === 'ar' ? ar : en).Records
  const name = `Live ${info.project.name} ${Date.now()}`
  await page.goto(
    `/${info.project.name}/app/competitors/${process.env.E2E_COMPETITOR_A_ID}/products`
  )
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )

  const form = page.getByRole('dialog')
  await page.getByRole('button', { name: t.product.add }).click()
  await form.getByLabel(t.product.name).fill(name)
  await form.getByLabel(t.product.sku).fill(name)
  await form.getByRole('button', { name: t.product.save }).click()
  const row = page.getByRole('row').filter({ hasText: name })
  await expect(row.getByText(t.state.awaiting)).toBeVisible({ timeout: 15_000 })
  await expect(row).toContainText(t.noPrice)

  await row.getByRole('button').click()
  await form.getByLabel(t.price.amount, { exact: true }).fill('46.5')
  await form.getByLabel(t.price.seen).selectOption('flyer')
  await form.getByRole('button', { name: t.price.save }).click()
  await expect(row.getByRole('status')).toHaveText(t.price.saved, { timeout: 15_000 })
  // Not approved, so there is still no current price.
  await expect(row).toContainText(t.noPrice)

  await row.getByRole('link').click()
  const waiting = page.getByRole('region', { name: t.history.waiting })
  await expect(waiting).toContainText('SAR 46.50', { timeout: 15_000 })
  await expect(waiting).toContainText(t.source.flyer)
  await expect(waiting.getByRole('button')).toHaveCount(0)
})

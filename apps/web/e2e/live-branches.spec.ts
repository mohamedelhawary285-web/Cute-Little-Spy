import { expect, test } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }

/**
 * LIVE branches and pictures (spec 015 US13): the form against the real API,
 * the local database and the local storage service, as the seeded Analyst. Run
 * with `pnpm e2e:live`.
 *
 * It leaves one branch with one picture awaiting review per run: an Analyst
 * cannot remove a record under review. `pnpm db:verify` clears them.
 */

test.skip(process.env.E2E_LIVE_API !== '1', 'live suite: run `pnpm e2e:live`')

test('an Analyst adds a branch with a picture, and only a signed address opens it', async ({
  page,
  request
}, info) => {
  const t = (info.project.name === 'ar' ? ar : en).Records
  const name = `Live ${info.project.name} ${Date.now()}`
  await page.goto(
    `/${info.project.name}/app/competitors/${process.env.E2E_COMPETITOR_A_ID}/branches`
  )
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )

  // A real JPEG with a marker where a camera writes its position.
  const drawn = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = 64
    canvas.getContext('2d')!.fillRect(0, 0, 64, 64)
    return canvas.toDataURL('image/jpeg').split(',')[1]!
  })
  const jpeg = Buffer.from(drawn, 'base64')
  const secret = Buffer.from('Exif\0\0GPS 24.7136,46.6753')
  const head = Buffer.from([0xff, 0xe1, 0, secret.length + 2])
  const photo = Buffer.concat([jpeg.subarray(0, 2), head, secret, jpeg.subarray(2)])

  const form = page.getByRole('dialog')
  await page.getByRole('button', { name: t.branch.add }).first().click()
  await form.getByLabel(t.branch.name).fill(name)
  await form.getByLabel(t.branch.region).selectOption({ index: 1 })
  await form.getByRole('button', { name: t.map.placeCentre }).click()
  await form
    .locator('input[type=file]')
    .setInputFiles([{ name: 'door.jpg', mimeType: 'image/jpeg', buffer: photo }])
  await form.getByLabel(t.pictures.text).fill('Door')
  await form.getByRole('button', { name: t.branch.save }).click()
  await expect(form).toHaveCount(0, { timeout: 20_000 })

  const row = page.getByRole('listitem').filter({ hasText: name })
  await expect(row.getByText(t.state.awaiting)).toBeVisible({ timeout: 15_000 })
  await row.getByRole('link').click()
  const picture = page.getByRole('figure').getByRole('img', { name: 'Door' })
  await expect(picture).toBeVisible({ timeout: 15_000 })
  // The browser really drew it, so our own policy lets the address through.
  await expect.poll(() => picture.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(64)

  const address = (await picture.getAttribute('src'))!
  const file = await request.get(address)
  expect(file.status()).toBe(200)
  expect((await file.body()).includes('GPS')).toBe(false)
  const unsigned = address.split('?')[0]!
  expect((await request.get(unsigned)).ok()).toBe(false)
  expect((await request.get(unsigned.replace('/sign/', '/public/'))).ok()).toBe(false)
})

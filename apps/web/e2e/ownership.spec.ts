import { randomUUID } from 'node:crypto'

import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Locator, type Page, type TestInfo } from '@playwright/test'

/**
 * Handing over ownership (spec 002 T086; US7, FR-034), against the stand-in
 * API. The words are those approved in T084. The emails are the API's, and
 * are tested there (`apps/api/tests/integration/test_ownership.py`).
 */

const PATH = '/app/admin/members'
const MOCK = 'http://127.0.0.1:4010'
const NEW = 'Sentinel Admin'

const WORDS = {
  en: {
    open: 'Hand over ownership',
    changeRole: 'Change role',
    who: 'New Owner',
    team: 'of Dune Coffee',
    effect: `${NEW} becomes the Owner at once, and you become an Admin.`,
    undo: `You cannot undo this yourself. Only ${NEW} can make you the Owner again.`,
    undoOther: `You cannot undo this yourself. Only ${NEW} or another Owner can make you the Owner again.`,
    emails: 'Both of you get an email about it.',
    assignments: '2 assignments will end.',
    cancel: 'Cancel',
    choose: 'Choose the new Owner.',
    done: `${NEW} is now the Owner, and you are an Admin.`,
    gone: 'This member is no longer in the team. The list is up to date now.',
    roles: { owner: 'Owner', admin: 'Admin' }
  },
  ar: {
    open: 'نقل الملكية',
    changeRole: 'تغيير الدور',
    who: 'المالك الجديد',
    team: 'ملكية Dune Coffee',
    effect: `يصبح ${NEW} المالك فورًا، ويصبح دورك «مسؤول».`,
    undo: 'لا يمكنك التراجع عن ذلك بنفسك. لا يمكنك استعادة الملكية إلا عن طريق المالك الجديد.',
    undoOther:
      'لا يمكنك التراجع عن ذلك بنفسك. لا يمكنك استعادة الملكية إلا عن طريق المالك الجديد أو مالك آخر.',
    emails: 'تصل إلى كل منكما رسالة بريد إلكتروني بذلك.',
    assignments: 'سينتهي إسنادان (2).',
    cancel: 'تراجع',
    choose: 'اختر المالك الجديد.',
    done: `${NEW} هو المالك الآن، ودورك «مسؤول».`,
    gone: 'لم يعد هذا العضو في الفريق. القائمة محدّثة الآن.',
    roles: { owner: 'مالك', admin: 'مسؤول' }
  }
}
const localeOf = (info: TestInfo) => info.project.name as 'en' | 'ar'
const words = (info: TestInfo) => WORDS[localeOf(info)]

/** A team of its own; `middles` as in `mock-admin.mjs`. */
async function open(page: Page, info: TestInfo, mode: string, ...middles: string[]) {
  const tenant = [mode, ...middles, randomUUID()].join('-')
  await page
    .context()
    .addCookies([{ name: 'active-tenant', value: tenant, url: info.project.use.baseURL! }])
  await page.goto(`/${localeOf(info)}${PATH}`)
  await page.waitForFunction(() => document.documentElement.dataset.hydrated === 'true')
  await expect(row(page, 'owner')).toBeVisible()
  return tenant
}

/** A table on a wide page, a list on a narrow one: whichever is shown. */
const row = (page: Page, emailLocal: string): Locator =>
  page
    .getByRole('row')
    .or(page.getByRole('listitem'))
    .filter({ visible: true })
    .filter({ has: page.getByText(`${emailLocal}@sentinel-members.example`, { exact: true }) })

const openers = (page: Page, info: TestInfo) =>
  page
    .getByRole('main')
    .getByRole('button', { name: words(info).open })
    .filter({ visible: true })

async function begin(page: Page, info: TestInfo) {
  await openers(page, info).click()
  const dialog = page.getByRole('dialog', { name: words(info).open })
  await expect(dialog).toBeVisible()
  return { dialog, who: dialog.getByLabel(words(info).who) }
}
const submit = (dialog: Locator, info: TestInfo) =>
  dialog.getByRole('button', { name: words(info).open }).click()

const call = (page: Page, tenant: string, path: string, method = 'GET', data?: unknown) =>
  page.request.fetch(`${MOCK}${path}`, { method, headers: { 'x-tenant-id': tenant }, data })
const roles = async (page: Page, tenant: string) => {
  const { items } = await (await call(page, tenant, '/members')).json()
  return Object.fromEntries(
    items.map((m: { email: string; role: string }) => [m.email.split('@')[0], m.role])
  ) as Record<string, string>
}

test('an Owner is offered it once, on their own row', async ({ page }, info) => {
  await open(page, info, 'owner', 'race')
  await expect(openers(page, info)).toHaveCount(1)
  await expect(row(page, 'owner').getByRole('button', { name: words(info).open })).toBeVisible()
})

for (const mode of ['admin', 'analyst']) {
  test(`is not offered to an ${mode}, and refused when asked directly`, async ({ page }, info) => {
    const tenant = await open(page, info, mode)
    await expect(openers(page, info)).toHaveCount(0)
    const before = await roles(page, tenant)
    const { items } = await (await call(page, tenant, '/members')).json()
    const answer = await call(page, tenant, '/members/transfer-ownership', 'POST', {
      to_user_id: items.find((m: { role: string }) => m.role === 'admin').user_id
    })
    expect(answer.status()).toBe(403)
    expect(await roles(page, tenant)).toEqual(before)
  })
}

test('names the new Owner, says who can undo it, and hands over', async ({ page }, info) => {
  const t = words(info)
  const tenant = await open(page, info, 'owner')
  const { dialog, who } = await begin(page, info)
  await expect(dialog).toContainText(t.team)
  // Nobody is chosen in advance, and the Owner is not on the list.
  await expect(who).toHaveValue('')
  await expect(who.getByRole('option', { name: 'Sentinel Owner' })).toHaveCount(0)
  await expect(dialog).not.toContainText(t.emails)
  // Joined before names were asked for: the address stands in for the name.
  await expect(who.getByRole('option', { name: /^nameless@/ })).toHaveCount(1)

  await who.selectOption({ label: NEW })
  for (const sentence of [t.effect, t.undo, t.emails]) await expect(dialog).toContainText(sentence)
  const { violations } = await new AxeBuilder({ page }).include('dialog[open]').analyze()
  expect(violations).toEqual([])

  await submit(dialog, info)
  await expect(dialog).toBeHidden()
  await expect(page.getByRole('status').filter({ hasText: t.done })).toBeVisible()
  expect(await roles(page, tenant)).toMatchObject({ owner: 'admin', admin: 'owner' })
  await expect(row(page, 'owner')).toContainText(t.roles.admin)
  await expect(row(page, 'admin')).toContainText(t.roles.owner)
  // An Admin now: the action is gone, and the focus did not go with it.
  await expect(openers(page, info)).toHaveCount(0)
  await expect(row(page, 'admin').getByRole('button', { name: t.changeRole })).toHaveCount(0)
  await expect.poll(() => page.evaluate(() => document.activeElement !== document.body)).toBe(true)
})

test('with another Owner it says that they can undo it too', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner', 'race')
  const { dialog, who } = await begin(page, info)
  // Somebody who is an Owner already cannot become one.
  await expect(who.getByRole('option', { name: 'Sentinel Secondowner' })).toHaveCount(0)
  await who.selectOption({ label: NEW })
  await expect(dialog).toContainText(t.undoOther)
})

test('says how many assignments a Field Supervisor gives up', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner')
  const { dialog, who } = await begin(page, info)
  await who.selectOption({ label: 'Sentinel Field' })
  await expect(dialog).toContainText(t.assignments)
  // Nobody else has any to lose.
  await who.selectOption({ label: NEW })
  await expect(dialog).toContainText(t.effect)
  await expect(dialog).not.toContainText(/assignment|إسناد/)
})

test('asks for a member when nobody was chosen', async ({ page }, info) => {
  const t = words(info)
  const tenant = await open(page, info, 'owner')
  const before = await roles(page, tenant)
  const { dialog, who } = await begin(page, info)
  await submit(dialog, info)
  await expect(dialog.getByRole('alert')).toContainText(t.choose)
  await expect(who).toBeFocused()
  await expect(who).toHaveAccessibleDescription(t.choose)
  await who.selectOption({ label: NEW })
  await expect(dialog.getByRole('alert')).toHaveCount(0)
  expect(await roles(page, tenant)).toEqual(before)
})

test('going back changes nothing and returns to the button', async ({ page }, info) => {
  const tenant = await open(page, info, 'owner')
  const before = await roles(page, tenant)
  const { dialog, who } = await begin(page, info)
  await who.selectOption({ label: NEW })
  await dialog.getByRole('button', { name: words(info).cancel }).click()
  await expect(dialog).toBeHidden()
  await expect(openers(page, info)).toBeFocused()
  expect(await roles(page, tenant)).toEqual(before)
})

test('a member who left meanwhile does not become the Owner', async ({ page }, info) => {
  const t = words(info)
  const tenant = await open(page, info, 'owner')
  const { dialog, who } = await begin(page, info)
  await who.selectOption({ label: NEW })
  const { items } = await (await call(page, tenant, '/members')).json()
  const { user_id } = items.find((m: { role: string }) => m.role === 'admin')
  expect((await call(page, tenant, `/members/${user_id}`, 'DELETE')).status()).toBe(204)
  await submit(dialog, info)
  await expect(dialog).toBeHidden()
  await expect(page.getByRole('alert').filter({ hasText: t.gone })).toBeVisible()
  await expect(row(page, 'admin')).toHaveCount(0)
  expect((await roles(page, tenant)).owner).toBe('owner')
})

test('fits a phone', async ({ page }, info) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await open(page, info, 'owner')
  const { dialog, who } = await begin(page, info)
  await who.selectOption({ label: NEW })
  const box = (await dialog.boundingBox())!
  expect(box.width).toBe(390)
  expect(Math.round(box.y + box.height)).toBe(844)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true
  )
})

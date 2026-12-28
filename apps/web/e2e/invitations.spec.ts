import { randomUUID } from 'node:crypto'

import { expect, test, type Locator, type Page, type TestInfo } from '@playwright/test'

import {
  TEXT,
  action,
  at,
  choose,
  dialog,
  entries,
  focusIsIn,
  invite,
  isAccessible,
  notice,
  overflow,
  row,
  rows,
  saved,
  saysWhen
} from './invitations-page'

/**
 * The invitations page (spec 002 T040; FR-014 to FR-022, FR-042), in both
 * languages. The words are those of the approved design
 * (checklists/design-approvals.md, T035). The mock is e2e/mock-admin.mjs.
 */

const PATH = '/app/admin/invitations'

const WORDS = {
  en: {
    title: 'Invitations',
    administration: 'Administration',
    invite: 'Invite someone',
    again: 'Send again',
    revoke: 'Revoke',
    role: 'Role',
    roles: {
      owner: 'Owner',
      admin: 'Admin',
      analyst: 'Analyst',
      viewer: 'Viewer',
      field: 'Field Supervisor'
    },
    notFound: 'This page does not exist'
  },
  ar: {
    title: 'الدعوات',
    administration: 'الإدارة',
    invite: 'دعوة شخص',
    again: 'أعد الإرسال',
    revoke: 'إلغاء الدعوة',
    role: 'الدور',
    roles: {
      owner: 'مالك',
      admin: 'مسؤول',
      analyst: 'محلل',
      viewer: 'مشاهد',
      field: 'مشرف ميداني'
    },
    notFound: 'هذه الصفحة غير موجودة'
  }
}
const localeOf = (info: TestInfo) => info.project.name as 'en' | 'ar'
const words = (info: TestInfo) => WORDS[localeOf(info)]

/** Opens a page as a person of the mock's `mode`, in a tenant of their own. */
async function open(page: Page, info: TestInfo, mode: string, path = PATH) {
  await page
    .context()
    .addCookies([
      { name: 'active-tenant', value: `${mode}-${randomUUID()}`, url: info.project.use.baseURL! }
    ])
  const response = await page.goto(`/${localeOf(info)}${path}`)
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )
  return response!
}

const heading = (page: Page, name: string) => page.getByRole('heading', { level: 1, name })

// ---------------------------------------------------------------------------
// Who may open it (Claude Code's part: role checks)
// ---------------------------------------------------------------------------

for (const role of ['owner', 'admin']) {
  test(`opens for ${role}, from the Administration group`, async ({ page }, info) => {
    const t = words(info)
    const response = await open(page, info, role)
    expect(response.status()).toBe(200)
    await expect(heading(page, t.title)).toBeVisible()
    const nav = page.getByRole('navigation')
    await expect(nav.getByRole('heading', { name: t.administration })).toBeVisible()
    await expect(nav.getByRole('link', { name: t.title, exact: true })).toHaveAttribute(
      'aria-current',
      'page'
    )
  })
}

for (const role of ['analyst', 'viewer', 'supervisor']) {
  test(`is "not found" for ${role}, and sends no address`, async ({ page }, info) => {
    const t = words(info)
    const response = await open(page, info, role)
    expect(response.status()).toBe(404)
    await expect(heading(page, t.notFound)).toBeVisible()
    // The server decides: every address of the mock ends like this.
    expect(await page.content()).not.toContain('invited.example')
    // No entry in the menu either, here or elsewhere in the app.
    const entry = page.getByRole('navigation').getByRole('link', { name: t.title, exact: true })
    await expect(entry).toHaveCount(0)
    // An Analyst has the group, for the members page only (UI contract).
    await expect(page.getByRole('heading', { name: t.administration })).toHaveCount(
      role === 'analyst' ? 1 : 0
    )
  })
}

test('an Admin is not offered the Owner role', async ({ page }, info) => {
  const t = words(info)
  const offered = async (mode: string) => {
    await open(page, info, mode)
    await page.getByRole('button', { name: t.invite }).first().click()
    const choices = page.getByRole('dialog').getByRole('group', { name: t.role })
    await expect(choices.getByRole('radio').first()).toBeVisible()
    return choices.getByRole('radio', { name: new RegExp(`^${t.roles.owner}`) }).count()
  }
  expect(await offered('admin')).toBe(0)
  expect(await offered('owner')).toBe(1)
})

test('an Admin cannot act on an Owner invitation', async ({ page }, info) => {
  const t = words(info)
  // The mock's one pending Owner invitation.
  const row = page
    .getByRole('row')
    .or(page.getByRole('listitem'))
    .filter({ hasText: 'boss@invited.example' })
    .filter({ visible: true })
  await open(page, info, 'admin')
  await expect(row).toHaveCount(1)
  await expect(row.getByRole('button')).toHaveCount(0)
  await open(page, info, 'owner')
  await expect(row.getByRole('button', { name: new RegExp(t.again) })).toBeVisible()
  await expect(row.getByRole('button', { name: new RegExp(t.revoke) })).toBeVisible()
})

// ---------------------------------------------------------------------------
// The page and its two dialogs
// ---------------------------------------------------------------------------

const all = (info: TestInfo) => ({ ...words(info), ...TEXT[localeOf(info)] })

test('the list says who was invited, by whom, and how it went', async ({ page }, info) => {
  const t = all(info)
  await open(page, info, 'owner')
  await expect(rows(page).first()).toContainText(at('boss'))
  for (const part of [t.roles.owner, t.status.pending, ...t.dates, `${t.by}Noura Al-Harbi`]) {
    await expect(row(page, 'boss')).toContainText(part)
  }
  await expect(rows(page).filter({ hasText: t.notSent })).toHaveCount(1)
  await expect(row(page, 'huda')).toContainText(t.notSent)
  await expect(row(page, 'khalid')).toContainText([t.status.accepted, t.status.replaced])
  await expect(row(page, 'fahad')).toContainText(t.status.expired)
  await expect(row(page, 'fahad')).toContainText(`${t.by}Sami Al-Qahtani`)
  // The sender's account is gone: no name, and no gap where it was.
  await expect(row(page, 'maha')).toContainText(t.status.revoked)
  await expect(row(page, 'maha')).not.toContainText(t.by.trim())
  await expect(row(page, 'maha')).not.toContainText('null')

  const erased = entries(page).filter({ hasText: t.erased })
  await expect(erased).toContainText(t.status.expired)
  await expect(page.getByText('erased-placeholder')).toHaveCount(0)

  // Only what can still be used or renewed has buttons.
  await expect(action(row(page, 'omar'), t.again)).toBeVisible()
  await expect(action(row(page, 'omar'), t.revoke)).toBeVisible()
  await expect(action(row(page, 'fahad'), t.again)).toBeVisible()
  await expect(action(row(page, 'fahad'), t.revoke)).toHaveCount(0)
  for (const ended of [row(page, 'khalid'), row(page, 'maha'), erased]) {
    await expect(ended.getByRole('button')).toHaveCount(0)
  }
})

test('a filter shows one status, with its own older ones', async ({ page }, info) => {
  const t = all(info)
  await open(page, info, 'owner')
  await choose(page, t.status.pending)
  await expect(rows(page)).toHaveCount(3)
  await choose(page, t.status.revoked)
  await expect(rows(page)).toHaveCount(1)
  await expect(row(page, 'maha')).toBeVisible()
  await choose(page, t.status.replaced)
  await expect(rows(page)).toHaveCount(1)
  await expect(row(page, 'khalid')).toContainText(t.status.replaced)
  await choose(page, t.status.expired)
  await expect(rows(page)).toHaveCount(1)
  await expect(row(page, 'fahad')).toBeVisible()
  await expect(entries(page).filter({ hasText: t.erased })).toBeVisible()

  await choose(page, t.status.accepted)
  await expect(row(page, 'maha')).toHaveCount(0)
  await expect(row(page, 'guest30')).toHaveCount(0)
  await choose(page, t.older)
  await expect(row(page, 'guest30')).toContainText(t.status.accepted)
  await expect(row(page, 'boss')).toHaveCount(0)
  await choose(page, t.all)
  await expect(row(page, 'boss')).toBeVisible()
})

test('older invitations are one click away', async ({ page }, info) => {
  const t = all(info)
  await open(page, info, 'owner')
  // The mock's page ends with the twelfth guest.
  await expect(row(page, 'guest12')).toBeVisible()
  await expect(row(page, 'guest13')).toHaveCount(0)
  await choose(page, t.older)
  await expect(row(page, 'guest13')).toBeVisible()
  await expect(row(page, 'guest30')).toBeVisible()
  await expect(page.getByText(t.older)).toHaveCount(0)
})

test('nobody invited, then the first one, then a filter without a match', async ({
  page
}, info) => {
  const t = all(info)
  await open(page, info, 'uninvited')
  await expect(page.getByRole('heading', { name: t.none })).toBeVisible()
  await expect(page.getByText(t.noneText)).toBeVisible()
  await expect(page.getByText(t.older)).toHaveCount(0)

  const { send } = await invite(page, t, 'sara', t.roles.viewer)
  await send.click()
  await expect(row(page, 'sara')).toBeVisible()
  await expect(page.getByText(t.none)).toHaveCount(0)
  await choose(page, t.status.revoked)
  await expect(page.getByText(t.noMatch, { exact: true })).toBeVisible()
  await expect(rows(page)).toHaveCount(0)
  await choose(page, t.showAll)
  await expect(row(page, 'sara')).toBeVisible()
})

test('a list that loads, and one that does not', async ({ page }, info) => {
  const t = all(info)
  const visit = async (mode: string) => {
    const url = info.project.use.baseURL!
    const cookie = { name: 'active-tenant', value: `${mode}-${randomUUID()}`, url }
    await page.context().addCookies([cookie])
    await page.goto(`/${localeOf(info)}${PATH}`, { waitUntil: 'commit' })
  }
  await visit('delayed')
  await expect(page.getByText(t.loading).or(page.getByLabel(t.loading)).first()).toBeAttached()
  await expect(row(page, 'boss')).toBeVisible({ timeout: 15_000 })

  await visit('unloaded')
  await expect(page.getByRole('heading', { name: t.broken })).toBeVisible()
  await expect(page.getByText(t.brokenText)).toBeVisible()
  await expect(page.getByText(t.none)).toHaveCount(0)
  const again = { name: t.loadAgain }
  await expect(page.getByRole('button', again).or(page.getByRole('link', again))).toBeVisible()
})

test('someone is invited', async ({ page }, info) => {
  const t = all(info)
  await open(page, info, 'owner')
  const { form, email, role, language, send } = await invite(page, t)
  await expect(form.getByRole('radio', { checked: true })).toHaveCount(1) // the language only
  await expect(language('English')).toBeChecked()
  const roles = form.getByRole('group', { name: t.role })
  await expect(roles.getByRole('radio')).toHaveCount(5)
  for (const line of t.explained) await expect(roles).toContainText(line)
  // Only a Field Supervisor gets regions (T078; regions-assignments.spec.ts).
  await role(t.roles.field).check()
  await expect(form.getByRole('group', { name: t.regions })).toBeVisible()

  await email.fill(at('sara'))
  await role(t.roles.viewer).check()
  await expect(form.getByRole('group', { name: t.regions })).toHaveCount(0)
  await send.click()
  await expect(notice(page, t.sent(at('sara')))).toBeVisible()
  await expect(form).toHaveCount(0)
  const added = rows(page).first()
  for (const part of [at('sara'), t.roles.viewer, t.status.pending, `${t.by}Sara Al-Otaibi`]) {
    await expect(added).toContainText(part)
  }
  await expect(added).not.toContainText(t.notSent)
  const sent = { email: at('sara'), role: 'viewer', locale: 'en', pending_assignments: [] }
  expect((await saved(page))[0]).toMatchObject(sent)
})

test("the email's language starts on the tenant's, and can be changed", async ({ page }, info) => {
  const t = all(info)
  await open(page, info, 'arabic')
  for (const [name, change, locale] of [
    ['sara', null, 'ar'],
    ['adam', 'English', 'en']
  ] as const) {
    const { form, email, role, language, send } = await invite(page, t)
    await expect(language('العربية')).toBeChecked()
    if (change) await language(change).check()
    await email.fill(at(name))
    await role(t.roles.analyst).check()
    await send.click()
    await expect(form).toHaveCount(0)
    await expect(row(page, name)).toBeVisible()
    expect((await saved(page))[0]).toMatchObject({ email: at(name), locale })
  }
})

test('focus goes into the dialog and back to its button', async ({ page }, info) => {
  const t = all(info)
  await open(page, info, 'owner')
  const before = await saved(page)
  const ways: ((form: Locator) => Promise<void>)[] = [
    () => page.keyboard.press('Escape'),
    (form) => form.getByRole('button', { name: t.cancel, exact: true }).click(),
    (form) => form.getByRole('button', { name: t.close, exact: true }).click()
  ]
  const opener = page.getByRole('main').getByRole('button', { name: t.invite }).first()
  for (const leave of ways) {
    const { form, email } = await invite(page, t)
    await expect.poll(() => focusIsIn(form)).toBe(true)
    await email.fill(at('sara'))
    await leave(form)
    await expect(form).toHaveCount(0)
    await expect(opener).toBeFocused()
  }

  const ask = action(row(page, 'omar'), t.revoke)
  for (const leave of ['Escape', t.keep]) {
    await ask.click()
    const question = dialog(page, t.ask)
    await expect(question).toContainText(t.askText(at('omar')))
    await expect.poll(() => focusIsIn(question)).toBe(true)
    if (leave === 'Escape') await page.keyboard.press(leave)
    else await question.getByRole('button', { name: leave }).click()
    await expect(question).toHaveCount(0)
    await expect(ask).toBeFocused()
  }
  await expect(row(page, 'omar')).toContainText(t.status.pending)
  expect(await saved(page)).toEqual(before)
})

test('a wrong field says so and keeps what was typed', async ({ page }, info) => {
  const t = all(info)
  await open(page, info, 'owner')
  const { form, email, role, send } = await invite(page, t)
  await send.click()
  await expect(form.getByText(t.noRole, { exact: true })).toBeVisible()
  await expect(email).toHaveAccessibleDescription(t.badAddress)

  await role(t.roles.analyst).check()
  await email.fill('omar@dune')
  await send.click()
  await expect(email).toHaveAttribute('aria-invalid', 'true')
  await expect(email).toHaveAccessibleDescription(t.badAddress)
  await expect(email).toBeFocused()
  await expect(form.getByText(t.noRole, { exact: true })).toHaveCount(0)

  // Refused by the API: the same place, and nothing is lost. An address that
  // differs only in capitals is the same address.
  for (const [address, message] of [
    [at('BOSS'), t.invited],
    [at('member'), t.member(at('member'))]
  ] as const) {
    await email.fill(address)
    await send.click()
    await expect(email).toHaveAccessibleDescription(message)
    await expect(email).toHaveValue(address)
    await expect(role(t.roles.analyst)).toBeChecked()
  }
  await email.fill(at('sara'))
  await send.click()
  await expect(form).toHaveCount(0)
  await expect(rows(page).first()).toContainText(at('sara'))
})

test.describe('the hourly limit', () => {
  // The time is the reader's: here, somebody in Riyadh.
  test.use({ timezoneId: 'Asia/Riyadh' })

  test('says when the next email can go', async ({ page }, info) => {
    const t = all(info)
    await open(page, info, 'limited')
    let asked = Date.now()
    await action(row(page, 'omar'), t.again).click()
    await saysWhen(page.getByText(t.limit), t.limit, asked)
    await expect(row(page, 'omar')).toContainText(t.status.pending)

    const { form, email, send } = await invite(page, t, 'sara', t.roles.viewer)
    asked = Date.now()
    await send.click()
    await saysWhen(form.getByText(t.limit), t.limit, asked)
    await expect(email).toHaveValue(at('sara'))
    await expect(row(page, 'sara')).toHaveCount(0)
  })
})

test('while it sends, and when the connection drops', async ({ page }, info) => {
  const t = all(info)
  await open(page, info, 'delayed')
  const slow = await invite(page, t, 'sara', t.roles.viewer)
  await slow.send.click()
  await expect(slow.form.getByRole('button', { name: t.sending })).toBeDisabled()
  await expect(slow.email).not.toBeEditable()
  await expect(notice(page, t.sent(at('sara')))).toBeVisible({ timeout: 15_000 })

  await open(page, info, 'lost')
  const { form, email, send } = await invite(page, t, 'sara', t.roles.viewer)
  await send.click()
  await expect(form.getByText(t.lost)).toBeVisible()
  await expect(email).toHaveValue(at('sara'))
  await expect(notice(page, t.sent(at('sara')))).toHaveCount(0)
  // It had arrived after all, which is why the message says to look.
  await page.reload()
  await expect(row(page, 'sara')).toHaveCount(1)
})

test('sending again acts at once and replaces the earlier one', async ({ page }, info) => {
  const t = all(info)
  await open(page, info, 'owner')
  for (const name of ['huda', 'fahad']) {
    await action(row(page, name), t.again).click()
    await expect(notice(page, t.resent(at(name)))).toBeVisible()
    await expect(page.getByRole('dialog')).toHaveCount(0)
    await expect(row(page, name)).toContainText([t.status.pending, t.status.replaced])
    await expect(rows(page).first()).toContainText(at(name))
    await expect(rows(page).first()).not.toContainText(t.notSent)
    await expect(row(page, name).last().getByRole('button')).toHaveCount(0)
  }
})

test('revoking asks first', async ({ page }, info) => {
  const t = all(info)
  await open(page, info, 'owner')
  await action(row(page, 'omar'), t.revoke).click()
  await dialog(page, t.ask).getByRole('button', { name: t.confirm }).click()
  await expect(notice(page, t.revoked(at('omar')))).toBeVisible()
  await expect(dialog(page, t.ask)).toHaveCount(0)
  await expect(row(page, 'omar')).toContainText(t.status.revoked)
  await expect(row(page, 'omar').getByRole('button')).toHaveCount(0)
  await expect(row(page, 'boss')).toContainText(t.status.pending)
})

test('someone was faster: nothing changes and the list is up to date', async ({ page }, info) => {
  const t = all(info)
  for (const name of [t.again, t.revoke]) {
    await open(page, info, 'outrun')
    await action(row(page, 'omar'), name).click()
    if (name === t.revoke) {
      await dialog(page, t.ask).getByRole('button', { name: t.confirm }).click()
    }
    await expect(page.getByText(t.faster)).toBeVisible()
    await expect(dialog(page, t.ask)).toHaveCount(0)
    await expect(row(page, 'omar')).toHaveCount(1)
    await expect(row(page, 'omar')).toContainText(t.status.accepted)
    await expect(row(page, 'omar').getByRole('button')).toHaveCount(0)
  }
})

test('on a phone it is a list, and the filter a select', async ({ page }, info) => {
  const t = all(info)
  await page.setViewportSize({ width: 390, height: 844 })
  await open(page, info, 'owner')
  const first = page.getByRole('listitem').filter({ hasText: at('boss') })
  for (const part of [t.status.pending, ...t.dates, `${t.by}Noura Al-Harbi`]) {
    await expect(first).toContainText(part)
  }
  await expect(page.getByRole('table')).toHaveCount(0)
  expect(await overflow(page)).toBe(0)

  const { form } = await invite(page, t)
  expect(await overflow(page)).toBe(0)
  await page.keyboard.press('Escape')
  await expect(form).toHaveCount(0)
  await action(row(page, 'omar'), t.revoke).click()
  await expect(dialog(page, t.ask)).toBeVisible()
  expect(await overflow(page)).toBe(0)
  await page.keyboard.press('Escape')

  await page.getByRole('combobox', { name: t.show }).selectOption({ label: t.status.revoked })
  await expect(rows(page)).toHaveCount(1)
  await expect(row(page, 'maha')).toBeVisible()
})

test('no serious accessibility fault on the page or in a dialog', async ({ page }, info) => {
  const t = all(info)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await open(page, info, 'owner')
  await expect(row(page, 'boss')).toBeVisible()
  await isAccessible(page, 'the page')
  const { form, send } = await invite(page, t)
  await isAccessible(page, 'the invite dialog')
  await send.click()
  await expect(form.getByText(t.noRole, { exact: true })).toBeVisible()
  await isAccessible(page, 'the invite dialog with errors')
  await page.keyboard.press('Escape')
  await action(row(page, 'omar'), t.revoke).click()
  await expect(dialog(page, t.ask)).toBeVisible()
  await isAccessible(page, 'the revoke question')
})

import { expect as baseExpect, test, type Page, type TestInfo } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }
import { entries, link } from './audit-page'
import { action, dialog, meetsWcag, row } from './invitations-page'
import {
  ASSIGNMENTS,
  button,
  card,
  FIRST,
  FREE,
  INVITATIONS,
  labelled,
  localeOf,
  open,
  REGIONS,
  words
} from './regions-assignments-page'

/**
 * WCAG 2.2 AA on the administration pages and "My area" (spec 002 T097;
 * SC-011): no serious fault in either theme, language or width, also in the
 * dialogs, the empty pages and the refusals. The account pages are in
 * `e2e-prod/account-a11y.spec.ts`. The teams are those of `mock-admin.mjs`,
 * `mock-regions.mjs` and `mock-audit.mjs`.
 */

// `next dev` draws one page at a time, and each state is checked four times.
const expect = baseExpect.configure({ timeout: 20_000 })
test.describe.configure({ timeout: 240_000 })
test.use({ contextOptions: { reducedMotion: 'reduce' } })

const MEMBERS = '/app/admin/members'
const AUDIT = '/app/admin/audit'
const MY_AREA = '/app/my-area'

const messages = (info: TestInfo) => (localeOf(info) === 'ar' ? ar : en)
const title = (page: Page, name: string) => page.getByRole('heading', { name, exact: true })
const alert = (page: Page, name: string) => page.getByRole('alert').filter({ hasText: name })

// ---------------------------------------------------------------------------
// Members
// ---------------------------------------------------------------------------

test('members: the list and the change of a role', async ({ page }, info) => {
  const { Admin, Account } = messages(info)
  const t = Admin.members
  await open(page, info, 'analyst', MEMBERS)
  await expect(page.getByText('Sentinel Viewer').first()).toBeAttached()
  await meetsWcag(page, 'read only', title(page, t.title))

  await open(page, info, 'owner', MEMBERS)
  const opener = labelled(page, t.changeRole, 'Sentinel Field')
  await meetsWcag(page, 'the list', opener)
  await opener.click()
  const form = dialog(page, t.changeTitle)
  await button(form, t.changeConfirm).click()
  await meetsWcag(page, 'no role chosen', form.getByText(t.problems.role))
  await form.getByRole('radio', { name: new RegExp(`^${Account.roles.viewer}`) }).check()
  // The two assignments that end.
  await meetsWcag(page, 'a role chosen', form.getByText(/2/))
  await button(form, t.changeConfirm).click()
  await expect(form).toHaveCount(0)
  await meetsWcag(
    page,
    'the role is changed',
    page.getByRole('status').filter({ hasText: 'Sentinel Field' })
  )
})

test('members: removing somebody, and handing over', async ({ page }, info) => {
  const t = messages(info).Admin.members
  await open(page, info, 'owner-last', MEMBERS)
  await labelled(page, t.remove, 'Sentinel Owner').click()
  const question = dialog(page, t.removeTitle)
  await meetsWcag(page, 'the question', question)
  await button(question, t.confirmRemove).click()
  await meetsWcag(page, 'the only Owner stays', alert(page, t.problems.lastOwner))

  await page.getByRole('main').getByRole('button', { name: t.transfer }).click()
  const form = dialog(page, t.transfer)
  await form.getByRole('button', { name: t.transfer }).click()
  await meetsWcag(page, 'nobody chosen', form.getByText(t.problems.newOwner))
  await form.getByLabel(t.newOwner).selectOption({ label: 'Sentinel Field' })
  await meetsWcag(page, 'a new Owner chosen', form.getByText(t.transferEmails))
})

// ---------------------------------------------------------------------------
// Invitations
// ---------------------------------------------------------------------------

test('invitations: the list and the invite dialog', async ({ page }, info) => {
  const t = messages(info).Admin.invitations
  const { roles, north } = words(info)
  await open(page, info, 'owner-tree', INVITATIONS)
  await meetsWcag(page, 'the list', row(page, 'planned'))

  await button(page, t.invite).click()
  const form = dialog(page, t.invite)
  await button(form, t.send).click()
  await meetsWcag(page, 'nothing filled in', form.getByText(t.problems.role))
  await form.getByRole('radio', { name: new RegExp(`^${roles.field}`) }).check()
  const region = form.getByRole('checkbox', { name: north })
  await region.check()
  await meetsWcag(page, 'inviting with regions', region)
})

test('invitations: revoking, and the hourly limit', async ({ page }, info) => {
  const t = messages(info).Admin.invitations
  await open(page, info, 'owner', INVITATIONS)
  await action(row(page, 'omar'), t.revoke).click()
  const question = dialog(page, t.ask)
  await meetsWcag(page, 'the question', question)
  await button(question, t.confirm).click()
  await meetsWcag(
    page,
    'it is revoked',
    page.getByRole('status').filter({ hasText: 'omar@invited.example' })
  )

  await open(page, info, 'limited', INVITATIONS)
  await action(row(page, 'omar'), t.again).click()
  await meetsWcag(page, 'the hourly limit', alert(page, '50'))
})

test('invitations: none, no match, and not loaded', async ({ page }, info) => {
  const t = messages(info).Admin.invitations
  await open(page, info, 'uninvited', INVITATIONS)
  await meetsWcag(page, 'nobody invited', title(page, t.none))
  await open(page, info, 'uninvited', `${INVITATIONS}?status=revoked`)
  await meetsWcag(page, 'no match', page.getByText(t.noMatch.revoked, { exact: true }))
  await open(page, info, 'unloaded', INVITATIONS)
  await meetsWcag(page, 'not loaded', title(page, t.broken))
})

// ---------------------------------------------------------------------------
// Regions
// ---------------------------------------------------------------------------

test('regions: the tree, a search, and adding one', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner-tree', REGIONS)
  await meetsWcag(page, 'the tree', labelled(page, t.edit, t.level(8)))
  await page.getByRole('searchbox', { name: t.find }).fill('Jeddah')
  await meetsWcag(page, 'no match', page.getByText(t.noMatch))
  await button(page, t.showAll).click()

  await labelled(page, t.below, t.west).click()
  const form = dialog(page, t.add)
  await form.getByRole('textbox', { name: t.nameEn }).fill('Sentinel West')
  await button(form, t.addRegion).click()
  await meetsWcag(page, 'a name is missing', form.getByText(t.names))
})

test('regions: moving and deleting one', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner-tree', REGIONS)
  await labelled(page, t.edit, t.alpha).click()
  const form = dialog(page, t.editRegion)
  await form.getByRole('combobox', { name: t.inside }).selectOption({ label: t.west })
  await meetsWcag(page, 'moving one', form.getByText(t.moveBoth))
  await button(form, t.cancel).click()

  await labelled(page, t.remove, t.west).click()
  const question = dialog(page, t.ask(t.west))
  await meetsWcag(page, 'the question', question)
  await button(question, t.confirmDelete).click()
  await meetsWcag(page, 'it is in use', alert(page, t.inUse))
})

test('regions: none, and not loaded', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner-bare', REGIONS)
  await meetsWcag(page, 'no region', title(page, t.noRegions))
  await open(page, info, 'owner-broken', REGIONS)
  await meetsWcag(page, 'not loaded', title(page, t.regionsBroken))
})

// ---------------------------------------------------------------------------
// Assignments
// ---------------------------------------------------------------------------

test('assignments: the three lists', async ({ page }, info) => {
  const t = words(info)
  const { key } = await open(page, info, 'owner-tree', ASSIGNMENTS)
  await meetsWcag(page, 'by person', card(page, FREE))
  await open(page, info, 'owner-tree', `${ASSIGNMENTS}?view=regions`, key)
  await meetsWcag(page, 'by region', card(page, t.west))
  await open(page, info, 'owner-tree', `${ASSIGNMENTS}?view=withdrawn`, key)
  await meetsWcag(
    page,
    'withdrawn',
    page.getByRole('main').getByText(t.former).filter({ visible: true })
  )
})

test('assignments: assigning and withdrawing', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner-tree', ASSIGNMENTS)
  await labelled(page, t.assign, FIRST).click()
  const form = dialog(page, t.assign)
  await button(form, t.confirmAssign).click()
  await meetsWcag(page, 'no region chosen', form.getByText(t.choose))
  const region = form.getByRole('radio', { name: t.harbour })
  await region.check()
  await meetsWcag(page, 'a region chosen', region)
  await button(form, t.cancel).click()

  await card(page, FIRST)
    .getByRole('button', { name: new RegExp(`^${t.withdraw}: ${t.west}`) })
    .click()
  await meetsWcag(page, 'the question', dialog(page, t.askWithdraw(t.west)))
})

test('assignments: nothing to show, and not loaded', async ({ page }, info) => {
  const t = words(info)
  for (const [mode, view, name] of [
    ['owner-bare', '', t.noRegions],
    ['owner-nofield-tree', '', t.noPeople],
    ['owner-bare', '?view=withdrawn', t.noneWithdrawn],
    ['owner-broken', '', t.assignmentsBroken]
  ] as const) {
    await open(page, info, mode, ASSIGNMENTS + view)
    await meetsWcag(page, `${mode}${view}`, title(page, name))
  }
})

// ---------------------------------------------------------------------------
// Activity log
// ---------------------------------------------------------------------------

test('activity log: the list, and older entries that do not load', async ({ page }, info) => {
  const t = messages(info).Admin.audit
  await open(page, info, 'owner-tree-short', AUDIT)
  await meetsWcag(page, 'the list', entries(page).first())
  await link(page, t.older).click()
  await meetsWcag(page, 'older entries', page.getByText(t.olderBroken))
})

test('activity log: a wrong period, no match, nothing yet, not loaded', async ({ page }, info) => {
  const t = messages(info).Admin.audit
  const wrong = '?from=2026-11-21&to=2026-11-01'
  await open(page, info, 'owner-tree', AUDIT + wrong)
  await meetsWcag(page, 'a wrong period', page.getByText(t.period))
  await open(page, info, 'owner-tree', `${AUDIT}?download=failed`)
  await expect(entries(page).first()).toBeVisible()
  await meetsWcag(page, 'no file', alert(page, t.downloadFailed))
  for (const [mode, query, name] of [
    ['owner-tree', '?action=review.reopened', t.none],
    ['owner-quiet', '', t.empty],
    ['owner-unread', '', t.broken]
  ] as const) {
    await open(page, info, mode, AUDIT + query)
    await meetsWcag(page, name, title(page, name))
  }
})

// ---------------------------------------------------------------------------
// My area, and what a role may not open
// ---------------------------------------------------------------------------

test('my area: the regions, none, not loaded, and refused', async ({ page }, info) => {
  const t = messages(info).MyArea
  for (const [mode, name] of [
    ['supervisor', t.title],
    ['unassigned', t.none],
    ['dropped', t.broken],
    ['owner', t.refused]
  ] as const) {
    await open(page, info, mode, MY_AREA)
    await meetsWcag(page, mode, title(page, name))
  }
})

test('what a role may not open is "not found"', async ({ page }, info) => {
  const { status } = await open(page, info, 'viewer', MEMBERS)
  expect(status).toBe(404)
  await meetsWcag(page, 'not found', title(page, words(info).notFound))
})

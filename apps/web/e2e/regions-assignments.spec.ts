import { expect, test, type Page } from '@playwright/test'

import { at, dialog, isAccessible, notice, overflow, row } from './invitations-page'
import {
  ASSIGNMENTS,
  FIRST,
  FREE,
  INVITATIONS,
  REGIONS,
  SECOND,
  alert,
  api,
  button,
  card,
  heading,
  labelled,
  localeOf,
  main,
  node,
  open,
  regionId,
  words
} from './regions-assignments-page'

/**
 * Regions, assignments and the regions of an invitation (spec 002 T074; US5,
 * FR-018, FR-035 to FR-038, D77), in both languages. The mock's tenants are in
 * e2e/mock-regions.mjs.
 */

// ---------------------------------------------------------------------------
// Who may open them (Claude Code's part: role checks)
// ---------------------------------------------------------------------------

for (const role of ['owner', 'admin']) {
  test(`both open for ${role}, with the ways to change them`, async ({ page }, info) => {
    const t = words(info)
    await open(page, info, `${role}-tree`, REGIONS)
    await expect(heading(page, t.regions)).toBeVisible()
    await expect(button(page, t.add)).toBeVisible()
    await expect(labelled(page, t.edit, t.north)).toBeVisible()
    await page
      .getByRole('navigation')
      .getByRole('link', { name: t.assignments, exact: true })
      .click()
    await expect(heading(page, t.assignments)).toBeVisible()
    await expect(labelled(page, t.assign, FREE)).toBeVisible()
  })
}

test('an Analyst reads both and changes neither', async ({ page }, info) => {
  const t = words(info)
  const { key } = await open(page, info, 'analyst-tree', REGIONS)
  await expect(node(page, t.alpha).last()).toBeVisible()
  await expect(button(page, t.add)).toHaveCount(0)
  await expect(main(page).locator('[aria-haspopup="dialog"]')).toHaveCount(0)
  await open(page, info, 'analyst-tree', ASSIGNMENTS, key)
  await expect(card(page, FIRST)).toContainText(t.north)
  await expect(main(page).locator('[aria-haspopup="dialog"]')).toHaveCount(0)
})

for (const role of ['viewer', 'supervisor']) {
  test(`both are "not found" for ${role}, and send no name`, async ({ page }, info) => {
    const t = words(info)
    for (const path of [REGIONS, ASSIGNMENTS]) {
      const { status } = await open(page, info, `${role}-tree`, path)
      expect(status).toBe(404)
      await expect(heading(page, t.notFound)).toBeVisible()
      expect(await page.content()).not.toContain('Sentinel')
      expect(await page.content()).not.toContain('سينتيل')
      await expect(page.getByRole('link', { name: t.regions, exact: true })).toHaveCount(0)
    }
  })
}

// ---------------------------------------------------------------------------
// Regions (US5 scenarios 1 and 2)
// ---------------------------------------------------------------------------

test('the tree is whole, eight levels deep, and folds', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner-tree', REGIONS)
  for (const name of [t.north, t.middle, t.alpha, t.west, t.harbour]) {
    await expect(main(page).getByText(name, { exact: true })).toBeVisible()
  }
  await expect(main(page).getByText(t.otherAlpha, { exact: true })).toBeVisible()
  // Each level is in the list of the one above.
  await expect(node(page, t.level(8))).toHaveCount(8)
  const fold = button(page, t.fold(t.north))
  await expect(fold).toHaveAttribute('aria-expanded', 'true')
  await fold.click()
  await expect(fold).toHaveAttribute('aria-expanded', 'false')
  await expect(main(page).getByText(t.alpha, { exact: true })).toHaveCount(0)
  await expect(main(page).getByText(t.harbour, { exact: true })).toBeVisible()

  // A search opens what it finds; afterwards the tree is as it was.
  const field = page.getByRole('searchbox', { name: t.find })
  await field.fill('ALPHA')
  await expect(main(page).getByRole('listitem')).toHaveCount(3)
  await expect(main(page).getByText(t.alpha, { exact: true })).toBeVisible()
  await field.fill('Jeddah')
  await expect(page.getByText(t.noMatch)).toBeVisible()
  await button(page, t.showAll).click()
  await expect(field).toBeFocused()
  await expect(main(page).getByText(t.alpha, { exact: true })).toHaveCount(0)
  await expect(main(page).getByText(t.north, { exact: true })).toBeVisible()
})

test('a region is added below another', async ({ page }, info) => {
  const t = words(info)
  const { key } = await open(page, info, 'owner-tree', REGIONS)
  const opener = labelled(page, t.below, t.west)
  await opener.click()
  const form = dialog(page, t.add)
  await expect(form.getByRole('textbox', { name: t.nameEn })).toBeFocused()
  await expect(form.getByRole('combobox', { name: t.inside })).toHaveValue(regionId(4))
  await expect(form.getByRole('combobox', { name: t.country })).toHaveValue('SA')
  await form.getByRole('textbox', { name: t.nameEn }).fill('Sentinel West')
  await button(form, t.addRegion).click()
  await expect(alert(form, t.names)).toBeVisible()
  await expect(form.getByRole('textbox', { name: t.nameAr })).toBeFocused()
  await form.getByRole('textbox', { name: t.nameAr }).fill('سينتيل الجديدة')
  await button(form, t.addRegion).click()
  await expect(alert(form, t.taken)).toBeVisible()
  await form.getByRole('textbox', { name: t.nameEn }).fill('Sentinel New')
  await button(form, t.addRegion).click()
  const name = localeOf(info) === 'ar' ? 'سينتيل الجديدة' : 'Sentinel New'
  await expect(notice(page, t.added(name, t.west))).toBeVisible()
  await expect(form).toBeHidden()
  await expect(opener).toBeFocused()
  await expect(node(page, name)).toHaveCount(2)
  const all = await api(page, key).list('/regions')
  expect(all.find((row) => row.name_en === 'Sentinel New')).toMatchObject({
    parent_region_id: regionId(4),
    country: 'SA'
  })
})

test('a ninth level is refused, and what was typed stays', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner-tree', REGIONS)
  await labelled(page, t.below, t.level(8)).click()
  const form = dialog(page, t.add)
  await form.getByRole('textbox', { name: t.nameEn }).fill('Sentinel Nine')
  await form.getByRole('textbox', { name: t.nameAr }).fill('سينتيل تسعة')
  await button(form, t.addRegion).click()
  await expect(alert(form, t.depth)).toBeVisible()
  await expect(form.getByRole('combobox', { name: t.inside })).toBeFocused()
  await form.getByRole('combobox', { name: t.inside }).selectOption({ label: t.top })
  await expect(alert(form, t.depth)).toHaveCount(0)
  await button(form, t.addRegion).click()
  const name = localeOf(info) === 'ar' ? 'سينتيل تسعة' : 'Sentinel Nine'
  await expect(notice(page, t.addedTop(name))).toBeVisible()
})

test('moving a region says who gains it and who loses it', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner-tree', REGIONS)
  await labelled(page, t.edit, t.middle).click()
  let form = dialog(page, t.editRegion)
  // Not inside itself, and not inside what is below it.
  const places = form.getByRole('combobox', { name: t.inside }).getByRole('option')
  await expect(places.filter({ hasText: t.north })).toHaveCount(1)
  for (const name of [t.middle, t.alpha]) {
    await expect(places.filter({ hasText: name })).toHaveCount(0)
  }
  await button(form, t.cancel).click()

  await labelled(page, t.edit, t.alpha).click()
  form = dialog(page, t.editRegion)
  await expect(form.getByText(t.moveBoth)).toHaveCount(0)
  await form.getByRole('combobox', { name: t.inside }).selectOption({ label: t.west })
  await expect(form.getByText(t.moveBoth)).toBeVisible()
  await button(form, t.save).click()
  await expect(notice(page, t.moved)).toBeVisible()
  await expect(node(page, t.alpha).first()).toContainText(t.west)
})

test('a region is deleted, unless something uses it', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner-tree', REGIONS)
  await labelled(page, t.remove, t.west).click()
  await button(dialog(page, t.ask(t.west)), t.confirmDelete).click()
  await expect(alert(page, t.inUse)).toBeVisible()
  await expect(node(page, t.west)).toHaveCount(1)

  await labelled(page, t.remove, t.alpha).click()
  await button(dialog(page, t.ask(t.alpha)), t.confirmDelete).click()
  await expect(notice(page, t.deleted)).toBeVisible()
  await expect(node(page, t.alpha)).toHaveCount(0)
  // The button went with its row, so the message has the focus.
  await expect
    .poll(() => page.evaluate(() => document.activeElement?.textContent))
    .toContain(t.deleted)
})

test('no region yet, no answer, and a lost answer', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner-bare', REGIONS)
  await expect(page.getByRole('heading', { name: t.noRegions })).toBeVisible()
  await expect(button(page, t.add)).toHaveCount(1)
  await open(page, info, 'owner-broken', REGIONS)
  await expect(page.getByRole('heading', { name: t.regionsBroken })).toBeVisible()
  await expect(page.getByRole('link', { name: t.again })).toBeVisible()
  await open(page, info, 'owner-broken', ASSIGNMENTS)
  await expect(page.getByRole('heading', { name: t.assignmentsBroken })).toBeVisible()

  await open(page, info, 'owner-cut', REGIONS)
  await labelled(page, t.edit, t.west).click()
  const form = dialog(page, t.editRegion)
  await form.getByRole('textbox', { name: t.nameEn }).fill('Sentinel Far West')
  await button(form, t.save).click()
  await expect(alert(form, t.lostSave)).toBeVisible()
  await expect(form.getByRole('textbox', { name: t.nameEn })).toHaveValue('Sentinel Far West')
})

// ---------------------------------------------------------------------------
// Assignments (US5 scenarios 3 to 6)
// ---------------------------------------------------------------------------

test('an assignment appears in "My area" and leaves it', async ({ page, browser }, info) => {
  const t = words(info)
  const { key } = await open(page, info, 'owner-tree', ASSIGNMENTS)
  const theirs = await (await browser.newContext({ baseURL: info.project.use.baseURL! })).newPage()
  await open(theirs, info, 'supervisor-tree', '/app/my-area', key)
  await expect(heading(theirs, t.myArea)).toBeVisible()
  await expect(theirs.getByText(t.north, { exact: true })).toBeVisible()
  await expect(theirs.getByText(t.harbour, { exact: true })).toHaveCount(0)

  const opener = labelled(page, t.assign, FIRST)
  await opener.click()
  const form = dialog(page, t.assign)
  const regions = form.getByRole('group', { name: t.region, exact: true })
  // Held already: no radio. Below one that is held: said, and still possible.
  await expect(regions.getByRole('radio', { name: t.west })).toHaveCount(0)
  await expect(regions.getByText(t.already)).toHaveCount(2)
  await expect(regions.getByText(t.included)).toHaveCount(3)
  await button(form, t.confirmAssign).click()
  await expect(alert(form, t.choose)).toBeVisible()
  await regions.getByRole('radio', { name: t.harbour }).check()
  await expect(alert(form, t.choose)).toHaveCount(0)
  await expect(form.getByRole('radio', { name: t.submit })).toBeChecked()
  // No store is offered (FR-038).
  await expect(form.getByText(t.store)).toHaveCount(0)
  await button(form, t.confirmAssign).click()
  await expect(notice(page, t.assigned(FIRST, t.harbour))).toBeVisible()
  await expect(opener).toBeFocused()
  await theirs.reload()
  await expect(theirs.getByText(t.harbour, { exact: true })).toBeVisible()

  await button(
    page,
    `${t.withdraw}: ${t.harbour}${localeOf(info) === 'ar' ? '،' : ','} ${FIRST}`
  ).click()
  await button(dialog(page, t.askWithdraw(t.harbour)), t.confirmWithdraw).click()
  await expect(notice(page, t.withdrawn(FIRST, t.harbour))).toBeVisible()
  await expect(card(page, FIRST)).not.toContainText(t.harbour)
  await theirs.reload()
  await expect(heading(theirs, t.myArea)).toBeVisible()
  await expect(theirs.getByText(t.harbour, { exact: true })).toHaveCount(0)
  await theirs.context().close()
})

test('who has no region comes first, and view only is a choice', async ({ page }, info) => {
  const t = words(info)
  const { key } = await open(page, info, 'admin-tree', ASSIGNMENTS)
  const cards = main(page).locator('section')
  await expect(cards).toHaveCount(3)
  await expect(cards.first()).toContainText(FREE)
  await expect(cards.first()).toContainText(t.nothing)
  await expect(card(page, FIRST)).toContainText(t.since)
  await labelled(page, t.assign, FREE).click()
  const form = dialog(page, t.assign)
  await form.getByRole('radio', { name: t.west }).check()
  await expect(form.getByText(t.includes)).toBeVisible()
  await form.getByRole('radio', { name: t.view }).check()
  await button(form, t.confirmAssign).click()
  await expect(notice(page, t.assigned(FREE, t.west))).toBeVisible()
  await expect(card(page, FREE)).toContainText(t.view)
  await expect(page.getByText(t.nothing)).toHaveCount(0)
  const all = await api(page, key).list('/assignments')
  expect(all.at(-1)).toMatchObject({
    region_id: regionId(4),
    scope_type: 'region',
    can_submit: false
  })
})

test('a region names every supervisor it has', async ({ page }, info) => {
  const t = words(info)
  const { key } = await open(page, info, 'owner-tree', ASSIGNMENTS)
  await page.getByRole('link', { name: t.views[1], exact: true }).click()
  await expect(page.getByText(t.several)).toBeVisible()
  await expect(card(page, t.west)).toContainText(FIRST)
  await expect(card(page, t.west)).toContainText(SECOND)
  // A name in the other script still starts where the line below it starts.
  const name = card(page, t.west).getByText(SECOND, { exact: true })
  const [box, under] = [await name.boundingBox(), await name.locator('+ span').boundingBox()]
  const start = (b: typeof box) => (localeOf(info) === 'ar' ? b!.x + b!.width : b!.x)
  expect(Math.abs(start(box) - start(under))).toBeLessThan(2)
  // Nobody has the eight levels, until somebody does.
  await expect(page.getByText(t.covered)).toHaveCount(0)
  await api(page, key).post('/assignments', {
    user_id: 'cccccccc-0000-4000-8000-000000000003',
    scope_type: 'region',
    region_id: regionId(11)
  })
  await page.reload()
  await expect(page.getByText(t.covered)).toBeVisible()
})

test('what was withdrawn stays, with who left the team', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner-tree', `${ASSIGNMENTS}?view=withdrawn`)
  const second = page.getByRole('row').filter({ hasText: SECOND })
  await expect(second).toContainText(t.until)
  await expect(second).toContainText(t.view)
  await expect(page.getByRole('row').filter({ hasText: t.former })).toContainText(t.harbour)
  await open(page, info, 'owner-bare', `${ASSIGNMENTS}?view=withdrawn`)
  await expect(page.getByRole('heading', { name: t.noneWithdrawn })).toBeVisible()
  await open(page, info, 'owner-bare', ASSIGNMENTS)
  await expect(page.getByRole('heading', { name: t.noRegions })).toBeVisible()
  await open(page, info, 'owner-nofield-tree', ASSIGNMENTS)
  await expect(page.getByRole('heading', { name: t.noPeople })).toBeVisible()
})

test('somebody else was faster, and a lost answer', async ({ page }, info) => {
  const t = words(info)
  const { key } = await open(page, info, 'owner-tree', ASSIGNMENTS)
  await labelled(page, t.assign, FREE).click()
  let form = dialog(page, t.assign)
  await form.getByRole('radio', { name: t.west }).check()
  await api(page, key).post('/assignments', {
    user_id: 'cccccccc-0000-4000-8000-000000000003',
    scope_type: 'region',
    region_id: regionId(4)
  })
  await button(form, t.confirmAssign).click()
  await expect(alert(page, t.hasIt)).toBeVisible()
  await expect(card(page, FREE)).toContainText(t.west)

  await open(page, info, 'owner-cut', ASSIGNMENTS)
  await labelled(page, t.assign, FREE).click()
  form = dialog(page, t.assign)
  await form.getByRole('radio', { name: t.west }).check()
  await button(form, t.confirmAssign).click()
  await expect(alert(form, t.lostAssign)).toBeVisible()
})

// ---------------------------------------------------------------------------
// The regions of an invitation (FR-018)
// ---------------------------------------------------------------------------

test('a Field Supervisor is invited with regions, and nobody else', async ({ page }, info) => {
  const t = words(info)
  const { key } = await open(page, info, 'owner-tree', INVITATIONS)
  await button(page, t.invite).first().click()
  const form = dialog(page, t.invite)
  const role = (name: string) => form.getByRole('radio', { name: new RegExp(`^${name}`) })
  const regions = form.getByRole('group', { name: t.regions })
  await form.getByRole('textbox', { name: t.email }).fill(at('sara'))
  await role(t.roles.viewer).check()
  await expect(regions).toHaveCount(0)
  await role(t.roles.field).check()
  await regions.getByRole('checkbox', { name: t.alpha }).check()
  // Choosing the one above takes it in.
  await regions.getByRole('checkbox', { name: t.north }).check()
  await expect(regions.getByRole('checkbox', { name: t.alpha })).toHaveCount(0)
  await expect(regions.getByText(t.chosen, { exact: true })).toHaveCount(2)
  await regions.getByRole('checkbox', { name: t.west }).check()
  await regions.getByRole('combobox', { name: t.canDo(t.west) }).selectOption({ label: t.view })
  // What is chosen stays in sight, whatever is searched for.
  await regions.getByRole('searchbox').fill('Jeddah')
  await expect(regions.getByRole('checkbox')).toHaveCount(2)

  await api(page, key).remove(`/regions/${regionId(3)}`)
  await button(form, t.send).click()
  await expect(notice(page, t.sent(at('sara')))).toBeVisible()
  const [newest] = await api(page, key).list('/invitations')
  expect(newest).toMatchObject({
    role: 'field_supervisor',
    pending_assignments: [
      { scope_type: 'region', region_id: regionId(1), can_submit: true },
      { scope_type: 'region', region_id: regionId(4), can_submit: false }
    ]
  })
  await expect(row(page, 'sara')).toContainText(t.north)
})

test('a chosen region that is gone by now is refused', async ({ page }, info) => {
  const t = words(info)
  const { key } = await open(page, info, 'owner-tree', INVITATIONS)
  await button(page, t.invite).first().click()
  const form = dialog(page, t.invite)
  await form.getByRole('textbox', { name: t.email }).fill(at('sara'))
  await form.getByRole('radio', { name: new RegExp(`^${t.roles.field}`) }).check()
  await form.getByRole('checkbox', { name: t.alpha }).check()
  await form.getByRole('checkbox', { name: t.harbour }).check()
  await api(page, key).remove(`/regions/${regionId(3)}`)
  await button(form, t.send).click()
  await expect(alert(form, t.regionGone)).toBeVisible()
  await expect(form.getByText(t.alpha, { exact: true })).toHaveCount(0)
  await expect(form.getByRole('checkbox', { name: t.harbour })).toBeChecked()
  await button(form, t.send).click()
  await expect(notice(page, t.sent(at('sara')))).toBeVisible()
})

test('the list names planned and skipped regions, and what was left out', async ({
  page
}, info) => {
  const t = words(info)
  const { key } = await open(page, info, 'owner-tree', INVITATIONS)
  await expect(row(page, 'planned')).toContainText(t.north)
  await expect(row(page, 'skipped')).toContainText(t.skipped)
  await api(page, key).remove(`/regions/${regionId(3)}`)
  await row(page, 'planned')
    .getByRole('button', { name: new RegExp(t.sendAgain) })
    .click()
  await expect(notice(page, t.dropped)).toBeVisible()
})

test('a team without regions can invite all the same', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'owner-bare', INVITATIONS)
  await button(page, t.invite).first().click()
  const form = dialog(page, t.invite)
  await form.getByRole('textbox', { name: t.email }).fill(at('sara'))
  await form.getByRole('radio', { name: new RegExp(`^${t.roles.field}`) }).check()
  await expect(form.getByText(t.laterNote)).toBeVisible()
  await button(form, t.send).click()
  await expect(notice(page, t.sent(at('sara')))).toBeVisible()
})

// ---------------------------------------------------------------------------
// Width and accessibility
// ---------------------------------------------------------------------------

const PHONE = { width: 360, height: 740 }
const looksRight = async (page: Page, where: string) => {
  expect(await overflow(page), where).toBe(0)
  await isAccessible(page, where)
}

test('the regions fit a phone, without a serious fault', async ({ page }, info) => {
  const t = words(info)
  await page.setViewportSize(PHONE)
  await open(page, info, 'owner-tree', REGIONS)
  await looksRight(page, 'the regions')
  await labelled(page, t.edit, t.alpha).click()
  const form = dialog(page, t.editRegion)
  await form.getByRole('combobox', { name: t.inside }).selectOption({ label: t.west })
  await looksRight(page, 'changing a region')
})

test('the assignments fit a phone, without a serious fault', async ({ page }, info) => {
  const t = words(info)
  await page.setViewportSize(PHONE)
  const { key } = await open(page, info, 'owner-tree', ASSIGNMENTS)
  await looksRight(page, 'by person')
  await labelled(page, t.assign, FIRST).click()
  await looksRight(page, 'assigning')
  for (const view of ['regions', 'withdrawn']) {
    await open(page, info, 'owner-tree', `${ASSIGNMENTS}?view=${view}`, key)
    await looksRight(page, view)
  }
})

test('inviting with regions fits a phone, without a serious fault', async ({ page }, info) => {
  const t = words(info)
  await page.setViewportSize(PHONE)
  await open(page, info, 'owner-tree', INVITATIONS)
  await button(page, t.invite).first().click()
  const form = dialog(page, t.invite)
  await form.getByRole('radio', { name: new RegExp(`^${t.roles.field}`) }).check()
  await form.getByRole('checkbox', { name: t.north }).check()
  await looksRight(page, 'inviting with regions')
})

import { randomUUID } from 'node:crypto'

import {
  expect,
  test,
  type Browser,
  type BrowserContext,
  type Locator,
  type Page,
  type TestInfo
} from '@playwright/test'

/**
 * The members page (spec 002 T068; US4 scenarios 1-6, SC-008, SC-010;
 * FR-032, FR-033), in both languages. The page is T072's to build, so these
 * journeys fail until it lands. The mock is e2e/mock-admin.mjs: sentinel
 * members only, and persona tenants (`viewer-p1-<uuid>` and friends) sharing
 * one store so a changed member's *next action* can be watched from their
 * own signed-in context, without signing out (SC-008).
 *
 * T067 is approved (checklists/design-approvals.md), so the exact English
 * dialog titles, column names and "(you)" marker below are pinned from
 * it, and the Arabic counterparts are patterns to reconcile at T098.
 * Everything else is found by role with en/ar name patterns, and state is
 * asserted on the row and through the API. Every string pinned beyond the
 * approved ones is flagged PINNED in the handoff report.
 *
 * There is deliberately no transfer-ownership journey here: T067 puts
 * transfer on no page in T072, and US7/T086 owns it.
 */

const PATH = '/app/admin/members'
const MOCK = 'http://127.0.0.1:4010'
const DOMAIN = 'sentinel-members.example'

const WORDS = {
  en: {
    // PINNED: proposed page title (Admin.members); pattern, not exact text.
    title: /members/i,
    // Frozen already (invitations page, T040).
    administration: 'Administration',
    notFound: 'This page does not exist',
    roles: {
      owner: 'Owner',
      admin: 'Admin',
      analyst: 'Analyst',
      viewer: 'Viewer',
      field_supervisor: 'Field Supervisor'
    },
    changeRole: /role/i,
    remove: /remove/i,
    loseAccess: /lose access|no longer|remove/i,
    assignments: /assignment|region/i,
    ownerNeeded: /owner.*(needs|must|at least|keep|last)|(needs|must|at least|keep|last).*owner/i,
    year: /2026/,
    // Approved at T067, exact in English.
    changeTitle: 'Change role',
    removeTitle: 'Remove member',
    columns: ['Person', 'Email', 'Role', 'Joined', 'Actions'],
    you: /\(you\)/
  },
  ar: {
    title: /الأعضاء|أعضاء/,
    administration: 'الإدارة',
    notFound: 'هذه الصفحة غير موجودة',
    roles: {
      owner: 'مالك',
      admin: 'مسؤول',
      analyst: 'محلل',
      viewer: 'مشاهد',
      field_supervisor: 'مشرف ميداني'
    },
    changeRole: /الدور/,
    remove: /إزالة|حذف/,
    loseAccess: /يفقد|لن يعود|لم يعد|إزالة|حذف/,
    assignments: /إسناد|منطقة|مناطق/,
    ownerNeeded: /مالك.*(يحتاج|يجب|واحد|أخير)|(يحتاج|يجب).*مالك/,
    year: /2026|٢٠٢٦/,
    // Arabic patterns, not yet frozen (T098): felicitous equivalents of the
    // approved English titles, columns and marker.
    changeTitle: /تغيير الدور|غيّر الدور/,
    removeTitle: /إزالة العضو|احذف العضو|إبعاد العضو/,
    columns: [/الشخص|الاسم/, /البريد الإلكتروني/, /الدور/, /تاريخ الانضمام|الانضمام/, /الإجراءات/],
    you: /\(أنت\)/
  }
}
const localeOf = (info: TestInfo) => info.project.name as 'en' | 'ar'
const words = (info: TestInfo) => WORDS[localeOf(info)]

const at = (name: string) => `${name}@${DOMAIN}`

/** A tenant for `mode`, sharing one store across its personas (last segment). */
const tenant = (mode: string, middles: string[] = [], uuid = randomUUID()) =>
  [mode, ...middles, uuid].join('-')

/** Opens a page with `tenantValue` as the active tenant. */
async function open(
  page: Page,
  info: TestInfo,
  tenantValue: string,
  path = PATH
): Promise<{ tenant: string; status: number }> {
  await page
    .context()
    .addCookies([{ name: 'active-tenant', value: tenantValue, url: info.project.use.baseURL! }])
  const response = await page.goto(`/${localeOf(info)}${path}`)
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )
  return { tenant: tenantValue, status: response!.status() }
}

/** A second signed-in context, as another member of the same store. */
async function asPersona(
  browser: Browser,
  info: TestInfo,
  personaTenant: string
): Promise<{ context: BrowserContext; page: Page }> {
  const context = await browser.newContext({ baseURL: info.project.use.baseURL! })
  const page = await context.newPage()
  await context.addCookies([
    { name: 'active-tenant', value: personaTenant, url: info.project.use.baseURL! }
  ])
  return { context, page }
}

const heading = (page: Page, name: string | RegExp) => page.getByRole('heading', { level: 1, name })

/** A table on a wide page, a list on a narrow one: whichever is shown. */
const entries = (page: Page) =>
  (page.getByRole('row').or(page.getByRole('listitem')) as Locator).filter({ visible: true })
const memberRow = (page: Page, emailLocal: string) =>
  // Exact: `owner@` is also the end of `secondowner@`.
  entries(page).filter({ has: page.getByText(at(emailLocal), { exact: true }) })

/**
 * The door for somebody without a usable team. Only the visit is watched: here
 * losing the last team brings back the default test team (`lib/auth/server.ts`),
 * so where `/enter` leads is proven with a real session (`e2e-prod/account.spec.ts`).
 */
const visitsEnter = (page: Page, info: TestInfo) =>
  page.waitForRequest(
    (request) =>
      request.isNavigationRequest() &&
      new URL(request.url()).pathname === `/${localeOf(info)}/enter`
  )

/** The confirmation dialog, by its (approved) title where one is given. */
const dialogOf = (page: Page, name?: string | RegExp) =>
  (name
    ? page.getByRole('dialog', { name }).or(page.getByRole('alertdialog', { name }))
    : page.getByRole('dialog').or(page.getByRole('alertdialog'))
  ).first()

const CANCEL = /cancel|close|keep|back|تراجع|إغلاق|إبقاء|عودة/i

/** The dialog's confirming button: the non-dismissing one. */
async function confirm(dialog: Locator) {
  const candidates = dialog.getByRole('button').filter({ hasNotText: CANCEL })
  await expect(candidates.first()).toBeVisible()
  await candidates.first().click()
}

/**
 * Starts a role change on `row` and picks `toLabel` (a frozen role label).
 * PINNED INTERACTION: a row action opens a confirmation naming the member
 * and the effect, with the new role chosen inside it (FR-033) — or, failing
 * that button, a role select on the row that then asks the same question.
 */
async function beginRoleChange(page: Page, row: Locator, toLabel: string) {
  const button = row.getByRole('button', { name: WORDS[localeOfPage(page)].changeRole })
  if ((await button.count()) > 0) {
    await button.first().click()
  } else {
    await row.getByRole('combobox').first().selectOption({ label: toLabel })
  }
  const dialog = dialogOf(page, WORDS[localeOfPage(page)].changeTitle)
  await expect(dialog).toBeVisible()
  const group = dialog.getByRole('group', { name: /role|الدور/i })
  const radio = group.getByRole('radio', { name: new RegExp(toLabel) })
  if ((await radio.count()) > 0) {
    await radio.first().check()
  } else {
    await dialog.getByRole('combobox', { name: /role|الدور/i }).selectOption({ label: toLabel })
  }
  return dialog
}

// The locale is in the path the test opened; helpers above need it without
// threading TestInfo through every call.
function localeOfPage(page: Page): 'en' | 'ar' {
  return page.url().includes('/ar/') ? 'ar' : 'en'
}

/** A refusal explanation naming the Owner rule is on screen (alert, status or dialog). */
async function expectOwnerRefusal(page: Page, pattern: RegExp) {
  await expect
    .poll(
      () =>
        page.evaluate((source) => {
          const rx = new RegExp(source, 'i')
          return [
            ...document.querySelectorAll(
              '[role="alert"],[role="status"],[role="dialog"],[role="alertdialog"]'
            )
          ]
            .filter((el) => el.getClientRects().length > 0)
            .some((el) => rx.test(el.textContent ?? ''))
        }, pattern.source),
      { timeout: 10_000 }
    )
    .toBe(true)
}

/** A page notice (the invitations page's notice slot) naming `needle`. */
async function expectNotice(page: Page, needle: RegExp) {
  await expect
    .poll(
      () =>
        page.evaluate((source) => {
          const rx = new RegExp(source, 'i')
          return ['status', 'alert']
            .flatMap((role) => [...document.querySelectorAll(`[role="${role}"]`)])
            .filter((el) => el.getClientRects().length > 0)
            .some((el) => rx.test(el.textContent ?? ''))
        }, needle.source),
      { timeout: 10_000 }
    )
    .toBe(true)
}

/** What the mock holds for this tenant: the members, or one answer. */
async function api(page: Page, tenantValue: string, path: string, method = 'GET', body?: unknown) {
  return page.request.fetch(`${MOCK}${path}`, {
    method,
    headers: { 'x-tenant-id': tenantValue, 'content-type': 'application/json' },
    data: body === undefined ? undefined : JSON.stringify(body)
  })
}
const apiMembers = async (page: Page, tenantValue: string) =>
  (await (await api(page, tenantValue, '/members')).json()).items as {
    user_id: string
    role: string
    email: string
    assignment_count: number
  }[]
const apiMe = async (page: Page, tenantValue: string) =>
  (await (await api(page, tenantValue, '/me')).json()) as {
    memberships: { role?: string }[]
  }

// ---------------------------------------------------------------------------
// Who may open it (Claude Code's part: role checks)
// ---------------------------------------------------------------------------

for (const role of ['owner', 'admin', 'analyst']) {
  test(`opens for ${role}, from the Administration group`, async ({ page }, info) => {
    const t = words(info)
    const { status } = await open(page, info, tenant(role))
    expect(status).toBe(200)
    await expect(heading(page, t.title)).toBeVisible()
    const nav = page.getByRole('navigation')
    await expect(nav.getByRole('heading', { name: t.administration })).toBeVisible()
    await expect(nav.getByRole('link', { name: t.title })).toHaveAttribute('aria-current', 'page')
    await expect(memberRow(page, 'owner')).toBeVisible()
  })
}

for (const [mode, role] of [
  ['supervisor', 'field_supervisor'],
  ['viewer', 'viewer']
] as const) {
  test(`is "not found" for ${role}, sends no member, and the API refuses`, async ({
    page
  }, info) => {
    const t = words(info)
    const mine = tenant(mode)
    const { status } = await open(page, info, mine)
    expect(status).toBe(404)
    await expect(heading(page, t.notFound)).toBeVisible()
    const html = await page.content()
    expect(html).not.toContain(DOMAIN)
    expect(html).not.toContain('Sentinel')
    await expect(page.getByRole('navigation').getByRole('link', { name: t.title })).toHaveCount(0)
    // The server refuses the list itself, not only the page.
    expect((await api(page, mine, '/members')).status()).toBe(403)
  })
}

test('an Analyst reads the list and has no controls anywhere', async ({ page }, info) => {
  await open(page, info, tenant('analyst'))
  await expect(heading(page, words(info).title)).toBeVisible()
  for (const emailLocal of ['owner', 'admin', 'analyst', 'field', 'viewer', 'nameless']) {
    const row = memberRow(page, emailLocal)
    await expect(row).toBeVisible()
    await expect(row.getByRole('button')).toHaveCount(0)
    await expect(row.getByRole('combobox')).toHaveCount(0)
  }
})

test('an Admin has no controls on an Owner row, and the API refuses both writes', async ({
  page
}, info) => {
  const t = words(info)
  const mine = tenant('admin')
  await open(page, info, mine)
  const owner = memberRow(page, 'owner')
  await expect(owner).toBeVisible()
  await expect(owner.getByRole('button')).toHaveCount(0)
  await expect(owner.getByRole('combobox')).toHaveCount(0)
  // Positive control: the same page does offer controls on other rows.
  const viewer = memberRow(page, 'viewer')
  await expect(viewer.getByRole('button').first()).toBeVisible()
  void t

  const members = await apiMembers(page, mine)
  const ownerId = members.find((m) => m.email === at('owner'))!.user_id
  expect((await api(page, mine, `/members/${ownerId}`, 'PATCH', { role: 'admin' })).status()).toBe(
    403
  )
  expect((await api(page, mine, `/members/${ownerId}`, 'DELETE')).status()).toBe(403)
})

test('an Analyst cannot change a role or remove by direct request', async ({ page }, info) => {
  const mine = tenant('analyst')
  await open(page, info, mine)
  const members = await apiMembers(page, mine)
  const viewerId = members.find((m) => m.email === at('viewer'))!.user_id
  expect(
    (await api(page, mine, `/members/${viewerId}`, 'PATCH', { role: 'analyst' })).status()
  ).toBe(403)
  expect((await api(page, mine, `/members/${viewerId}`, 'DELETE')).status()).toBe(403)
})

// ---------------------------------------------------------------------------
// What the list shows (US4 scenario 1)
// ---------------------------------------------------------------------------

test('each member is shown with name, email, role and joining year; the nameless by email', async ({
  page
}, info) => {
  const t = words(info)
  await open(page, info, tenant('owner'))
  await expect(heading(page, t.title)).toBeVisible()
  // The approved columns (exact in English; Arabic patterns flagged).
  for (const column of t.columns) {
    await expect(page.getByRole('columnheader', { name: column })).toBeVisible()
  }
  // Only the signed-in person's own row carries the marker.
  await expect(memberRow(page, 'owner')).toContainText(t.you)

  const expected: [string, string, string][] = [
    ['owner', 'Sentinel Owner', t.roles.owner],
    ['admin', 'Sentinel Admin', t.roles.admin],
    ['analyst', 'Sentinel Analyst', t.roles.analyst],
    ['field', 'Sentinel Field', t.roles.field_supervisor],
    ['viewer', 'Sentinel Viewer', t.roles.viewer]
  ]
  for (const [emailLocal, name, roleLabel] of expected) {
    const row = memberRow(page, emailLocal)
    await expect(row).toBeVisible()
    await expect(row).toContainText(name)
    await expect(row).toContainText(at(emailLocal))
    await expect(row).toContainText(roleLabel)
    await expect(row).toContainText(t.year)
  }

  const nameless = memberRow(page, 'nameless')
  await expect(nameless).toBeVisible()
  await expect(nameless).toContainText(t.roles.analyst)
  await expect(nameless).toContainText(t.year)
  // Ids behind the rows are never shown.
  await expect(page.getByRole('main')).not.toContainText('aaaaaaaa-')
  await expect(page.getByRole('main')).not.toContainText('cccccccc-')
})

// ---------------------------------------------------------------------------
// Changing and removing (US4 scenarios 2 and 3; SC-008)
// ---------------------------------------------------------------------------

test('a role change applies, and on their next action the member reads the list (SC-008)', async ({
  browser,
  page
}, info) => {
  const t = words(info)
  const uuid = randomUUID()
  const mine = tenant('owner', [], uuid)
  await open(page, info, mine)

  const row = memberRow(page, 'viewer')
  const dialog = await beginRoleChange(page, row, t.roles.analyst)
  // The confirmation names the person and the effect (FR-033).
  await expect(dialog).toContainText('Sentinel Viewer')
  await expect(dialog).toContainText(t.roles.analyst)
  await confirm(dialog)

  await expect(memberRow(page, 'viewer')).toContainText(t.roles.analyst)
  const members = await apiMembers(page, mine)
  expect(members.find((m) => m.email === at('viewer'))!.role).toBe('analyst')

  // Their next action, signed in as themselves with no sign-out: /me says
  // Analyst, and the page they could not open now opens, read-only.
  const personaTenant = tenant('viewer', ['p1'], uuid)
  expect((await apiMe(page, personaTenant)).memberships[0]?.role).toBe('analyst')
  const { context, page: theirs } = await asPersona(browser, info, personaTenant)
  const opened = await open(theirs, info, personaTenant)
  expect(opened.status).toBe(200)
  await expect(heading(theirs, t.title)).toBeVisible()
  await expect(memberRow(theirs, 'viewer').getByRole('button')).toHaveCount(0)
  await context.close()
})

test("a Field Supervisor's role-change dialog says how many assignments end (US4 scenario 3)", async ({
  page
}, info) => {
  const t = words(info)
  const mine = tenant('owner')
  await open(page, info, mine)

  // C1: the count the dialog must state, from the member payload itself.
  const before = await apiMembers(page, mine)
  expect(before.find((m) => m.email === at('field'))!.assignment_count).toBe(2)
  expect(before.find((m) => m.email === at('viewer'))!.assignment_count).toBe(0)

  const dialog = await beginRoleChange(page, memberRow(page, 'field'), t.roles.viewer)
  await expect(dialog).toContainText('Sentinel Field')
  await expect(dialog).toContainText(t.assignments)
  // The mock's supervisor has exactly 2 current assignments (1 revoked).
  await expect(dialog).toContainText(/2|٢/)
  await confirm(dialog)

  await expect(memberRow(page, 'field')).toContainText(t.roles.viewer)
  const members = await apiMembers(page, mine)
  expect(members.find((m) => m.email === at('field'))!.role).toBe('viewer')
  expect(members.find((m) => m.email === at('field'))!.assignment_count).toBe(0)
})

test('a removal applies, and on their next action the member is out (SC-008)', async ({
  browser,
  page
}, info) => {
  const t = words(info)
  const uuid = randomUUID()
  const mine = tenant('owner', [], uuid)
  await open(page, info, mine)

  await memberRow(page, 'analyst').getByRole('button', { name: t.remove }).first().click()
  const dialog = dialogOf(page, t.removeTitle)
  await expect(dialog).toBeVisible()
  await expect(dialog).toContainText('Sentinel Analyst')
  await expect(dialog).toContainText(t.loseAccess)
  await confirm(dialog)

  // C2: removing another member stays on this page, with its notice.
  await expect(page).toHaveURL(new RegExp(`/app/admin/members(\\?|$)`))
  await expectNotice(page, /Sentinel Analyst|analyst@sentinel-members\.example/)
  await expect(memberRow(page, 'analyst')).toHaveCount(0)
  const members = await apiMembers(page, mine)
  expect(members.map((m) => m.email)).not.toContain(at('analyst'))

  // Their next action: no membership, and no member data on the way out.
  const personaTenant = tenant('analyst', ['p1'], uuid)
  expect((await apiMe(page, personaTenant)).memberships).toEqual([])
  const { context, page: theirs } = await asPersona(browser, info, personaTenant)
  const sentAway = visitsEnter(theirs, info)
  const answer = await theirs.goto(`/${localeOf(info)}${PATH}`, { waitUntil: 'commit' })
  expect(await answer!.text()).not.toContain(DOMAIN)
  await sentAway
  await context.close()
})

test('removing yourself lands on /enter (C2)', async ({ browser }, info) => {
  const t = words(info)
  const uuid = randomUUID()
  // Two Owners, so the last-Owner guard is not what answers here.
  const mine = tenant('owner', ['p1', 'race'], uuid)
  const { context, page } = await asPersona(browser, info, mine)
  await open(page, info, mine)

  const mine_ = memberRow(page, 'owner')
  await expect(mine_).toContainText(t.you)
  await mine_.getByRole('button', { name: t.remove }).first().click()
  const dialog = dialogOf(page, t.removeTitle)
  await expect(dialog).toBeVisible()
  await expect(dialog).toContainText('Sentinel Owner')
  await expect(dialog).toContainText(t.loseAccess)
  const sentAway = visitsEnter(page, info)
  await confirm(dialog)
  await sentAway
  expect((await apiMe(page, mine)).memberships).toEqual([])
  await context.close()
})

test('demoting yourself to Viewer lands on the dashboard (C2)', async ({ page }, info) => {
  const t = words(info)
  const mine = tenant('admin')
  await open(page, info, mine)

  const own = memberRow(page, 'admin')
  await expect(own).toContainText(t.you)
  const dialog = await beginRoleChange(page, own, t.roles.viewer)
  await expect(dialog).toContainText('Sentinel Admin')
  await expect(dialog).toContainText(t.roles.viewer)
  await confirm(dialog)

  await expect(page).toHaveURL(new RegExp(`/${localeOf(info)}/app$`))
  expect((await apiMe(page, mine)).memberships[0]?.role).toBe('viewer')
})

// ---------------------------------------------------------------------------
// The last Owner (US4 scenario 4, SC-010) and two Owners at once (scenario 6)
// ---------------------------------------------------------------------------

test('removing the only Owner is refused, with the reason, and nothing changes', async ({
  page
}, info) => {
  const t = words(info)
  const mine = tenant('owner', ['last'])
  await open(page, info, mine)

  await memberRow(page, 'owner').getByRole('button', { name: t.remove }).first().click()
  const dialog = dialogOf(page, t.removeTitle)
  await expect(dialog).toBeVisible()
  await expect(dialog).toContainText('Sentinel Owner')
  await expect(dialog).toContainText(t.loseAccess)
  await confirm(dialog)

  await expectOwnerRefusal(page, t.ownerNeeded)
  // A refusal closes the dialog and refreshes the list (T067 C2).
  await expect(dialogOf(page)).toHaveCount(0)
  await expect(memberRow(page, 'owner')).toContainText(t.roles.owner)
  const members = await apiMembers(page, mine)
  expect(members.filter((m) => m.role === 'owner').map((m) => m.email)).toEqual([at('owner')])
  // The API slug behind the explanation (problems.py, already frozen).
  const ownerId = members[0]!.user_id
  expect((await api(page, mine, `/members/${ownerId}`, 'DELETE')).status()).toBe(409)
})

test('changing the only Owner’s role is refused, with the reason, and nothing changes', async ({
  page
}, info) => {
  const t = words(info)
  const mine = tenant('owner', ['last'])
  await open(page, info, mine)

  const dialog = await beginRoleChange(page, memberRow(page, 'owner'), t.roles.admin)
  await expect(dialog).toContainText('Sentinel Owner')
  await expect(dialog).toContainText(t.roles.admin)
  await confirm(dialog)

  await expectOwnerRefusal(page, t.ownerNeeded)
  await expect(dialogOf(page)).toHaveCount(0)
  await expect(memberRow(page, 'owner')).toContainText(t.roles.owner)
  const members = await apiMembers(page, mine)
  expect(members.find((m) => m.email === at('owner'))!.role).toBe('owner')
})

test('two Owners removing themselves at once: one succeeds, one Owner remains (US4 scenario 6)', async ({
  browser
}, info) => {
  const t = words(info)
  const uuid = randomUUID()
  const first = tenant('owner', ['p1', 'race'], uuid)
  const second = tenant('owner', ['p2', 'race'], uuid)

  const a = await asPersona(browser, info, first)
  const b = await asPersona(browser, info, second)
  await open(a.page, info, first)
  await open(b.page, info, second)

  // Both confirmations are open before either confirms: the same moment.
  await memberRow(a.page, 'owner').getByRole('button', { name: t.remove }).first().click()
  const dialogA = dialogOf(a.page, t.removeTitle)
  await expect(dialogA).toContainText('Sentinel Owner')
  await memberRow(b.page, 'secondowner').getByRole('button', { name: t.remove }).first().click()
  const dialogB = dialogOf(b.page, t.removeTitle)
  await expect(dialogB).toContainText('Sentinel Secondowner')

  const sentAway = visitsEnter(a.page, info)
  await confirm(dialogA)
  await sentAway
  expect((await apiMe(a.page, first)).memberships).toEqual([])

  // The second is now the last Owner: refused, told why, still a member.
  await confirm(dialogB)
  await expectOwnerRefusal(b.page, t.ownerNeeded)
  const members = await apiMembers(b.page, second)
  expect(members.filter((m) => m.role === 'owner').map((m) => m.email)).toEqual([at('secondowner')])

  await a.context.close()
  await b.context.close()
})

// ---------------------------------------------------------------------------
// Acting on a stale page shows the current state (T072)
// ---------------------------------------------------------------------------

test('someone was faster with a role change: the current role is shown, the stale one is not applied', async ({
  page
}, info) => {
  const t = words(info)
  const mine = tenant('owner', ['stale'])
  await open(page, info, mine)

  const dialog = await beginRoleChange(page, memberRow(page, 'viewer'), t.roles.admin)
  await confirm(dialog)
  await expect(dialogOf(page)).toHaveCount(0)

  // The rival made the Viewer a Field Supervisor first (mock stale mode).
  await expect(memberRow(page, 'viewer')).toContainText(t.roles.field_supervisor)
  const members = await apiMembers(page, mine)
  expect(members.find((m) => m.email === at('viewer'))!.role).toBe('field_supervisor')
})

test('someone was faster with a removal: the member is still there, in their current role', async ({
  page
}, info) => {
  const t = words(info)
  const mine = tenant('owner', ['stale'])
  await open(page, info, mine)

  await memberRow(page, 'analyst').getByRole('button', { name: t.remove }).first().click()
  const dialog = dialogOf(page, t.removeTitle)
  await expect(dialog).toBeVisible()
  await confirm(dialog)
  await expect(dialogOf(page)).toHaveCount(0)

  // The rival changed the Analyst to a Viewer first; the row says so now.
  await expect(memberRow(page, 'analyst')).toContainText(t.roles.viewer)
  const members = await apiMembers(page, mine)
  expect(members.find((m) => m.email === at('analyst'))!.role).toBe('viewer')
})

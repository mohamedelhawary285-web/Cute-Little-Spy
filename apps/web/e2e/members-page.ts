import { randomUUID } from 'node:crypto'

import {
  expect,
  type Browser,
  type BrowserContext,
  type Locator,
  type Page,
  type TestInfo
} from '@playwright/test'

/**
 * The words of the members page and the ways to reach its parts, for
 * members.spec.ts. Everything is found by role with English and Arabic names.
 */

export const PATH = '/app/admin/members'
const MOCK = 'http://127.0.0.1:4010'
export const DOMAIN = 'sentinel-members.example'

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
export const localeOf = (info: TestInfo) => info.project.name as 'en' | 'ar'
export const words = (info: TestInfo) => WORDS[localeOf(info)]

export const at = (name: string) => `${name}@${DOMAIN}`

/** A tenant for `mode`, sharing one store across its personas (last segment). */
export const tenant = (mode: string, middles: string[] = [], uuid = randomUUID()) =>
  [mode, ...middles, uuid].join('-')

/** Opens a page with `tenantValue` as the active tenant. */
export async function open(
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
export async function asPersona(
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

export const heading = (page: Page, name: string | RegExp) =>
  page.getByRole('heading', { level: 1, name })

/** A table on a wide page, a list on a narrow one: whichever is shown. */
const entries = (page: Page) =>
  (page.getByRole('row').or(page.getByRole('listitem')) as Locator).filter({ visible: true })
export const memberRow = (page: Page, emailLocal: string) =>
  // Exact: `owner@` is also the end of `secondowner@`.
  entries(page).filter({ has: page.getByText(at(emailLocal), { exact: true }) })

/**
 * The door for somebody without a usable team. Only the visit is watched: here
 * losing the last team brings back the default test team (`lib/auth/server.ts`),
 * so where `/enter` leads is proven with a real session (`e2e-prod/account.spec.ts`).
 */
export const visitsEnter = (page: Page, info: TestInfo) =>
  page.waitForRequest(
    (request) =>
      request.isNavigationRequest() &&
      new URL(request.url()).pathname === `/${localeOf(info)}/enter`
  )

/** The confirmation dialog, by its (approved) title where one is given. */
export const dialogOf = (page: Page, name?: string | RegExp) =>
  (name
    ? page.getByRole('dialog', { name }).or(page.getByRole('alertdialog', { name }))
    : page.getByRole('dialog').or(page.getByRole('alertdialog'))
  ).first()

const CANCEL = /cancel|close|keep|back|تراجع|إغلاق|إبقاء|عودة/i

/** The dialog's confirming button: the non-dismissing one. */
export async function confirm(dialog: Locator) {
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
export async function beginRoleChange(page: Page, row: Locator, toLabel: string) {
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
export async function expectOwnerRefusal(page: Page, pattern: RegExp) {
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
export async function expectNotice(page: Page, needle: RegExp) {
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
export async function api(
  page: Page,
  tenantValue: string,
  path: string,
  method = 'GET',
  body?: unknown
) {
  return page.request.fetch(`${MOCK}${path}`, {
    method,
    headers: { 'x-tenant-id': tenantValue, 'content-type': 'application/json' },
    data: body === undefined ? undefined : JSON.stringify(body)
  })
}
export const apiMembers = async (page: Page, tenantValue: string) =>
  (await (await api(page, tenantValue, '/members')).json()).items as {
    user_id: string
    role: string
    email: string
    assignment_count: number
  }[]
export const apiMe = async (page: Page, tenantValue: string) =>
  (await (await api(page, tenantValue, '/me')).json()) as {
    memberships: { role?: string }[]
  }

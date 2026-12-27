import { randomUUID } from 'node:crypto'

import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page, type TestInfo } from '@playwright/test'

/**
 * "My area", the first page of a Field Supervisor (spec 002 T018; FR-002 to
 * FR-004, FR-042, FR-046), in both languages. The words are those of the
 * approved design (checklists/design-approvals.md, T012). The mock's modes are
 * in e2e/mock-regions.mjs.
 */

const WORDS = {
  en: {
    title: 'My area',
    count: 'You cover 3 regions.',
    submit: 'You can submit here',
    view: 'View only',
    // Sentinel names (mock-regions.mjs): real place names also occur in the
    // app's own copy/timezone, so they cannot prove a leak on this page.
    regions: { submit: ['Sentinel North', 'Sentinel East'], view: ['Sentinel West'] },
    includes: 'Each region includes everything below it.',
    none: 'No region is assigned to you yet',
    ask: 'Ask an administrator to assign one.',
    broken: 'Your regions did not load',
    again: 'Load again',
    refused: 'You cannot open My area',
    only: 'It is only for Field Supervisors.',
    dashboard: 'Go to the dashboard',
    menu: 'Menu'
  },
  ar: {
    title: 'منطقتي',
    count: 'تغطي 3 مناطق.',
    submit: 'يمكنك الإرسال هنا',
    view: 'للاطلاع فقط',
    regions: {
      submit: ['منطقة سينتيل الشمالية', 'منطقة سينتيل الشرقية'],
      view: ['منطقة سينتيل الغربية']
    },
    includes: 'تشمل كل منطقة جميع ما يندرج تحتها.',
    none: 'لم تُسند إليك أي منطقة بعد',
    ask: 'اطلب من أحد المسؤولين إسناد منطقة إليك',
    broken: 'لم تُحمَّل مناطقك',
    again: 'أعد التحميل',
    refused: 'لا يمكنك فتح صفحة منطقتي',
    only: 'هي مخصصة للمشرفين الميدانيين فقط.',
    dashboard: 'انتقل إلى لوحة المؤشرات',
    menu: 'القائمة'
  }
}
const localeOf = (info: TestInfo) => info.project.name as 'en' | 'ar'
const words = (info: TestInfo) => WORDS[localeOf(info)]

/** Opens a page as a person of the mock's `mode`, in a tenant of their own. */
async function open(page: Page, info: TestInfo, mode: string, path = '/app/my-area') {
  await page.context().addCookies([
    {
      name: 'active-tenant',
      value: `${mode}-${randomUUID()}`,
      url: info.project.use.baseURL!
    }
  ])
  const response = await page.goto(`/${localeOf(info)}${path}`)
  expect(response!.status(), `${path} exists`).not.toBe(404)
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )
}

/** The page's own heading: the app's "not found" page has one too. */
const heading = (page: Page, name: string) => page.getByRole('heading', { level: 1, name })

// ---------------------------------------------------------------------------
// Who may open it (Claude Code's part: role checks)
// ---------------------------------------------------------------------------

for (const role of ['owner', 'admin', 'analyst', 'viewer']) {
  test(`refused for ${role}, with the way out and no region`, async ({ page }, info) => {
    const t = words(info)
    await open(page, info, role)
    await expect(heading(page, t.refused)).toBeVisible()
    await expect(page.getByText(t.only)).toBeVisible()
    await expect(page.getByRole('link', { name: t.dashboard })).toHaveAttribute(
      'href',
      `/${localeOf(info)}/app`
    )
    // The server decides: the names are not in what it sent, hidden or not.
    const html = await page.content()
    for (const region of [...t.regions.submit, ...t.regions.view]) {
      expect(html).not.toContain(region)
    }
  })
}

test('only a Field Supervisor has it in the navigation', async ({ page }, info) => {
  const t = words(info)
  const link = page.getByRole('navigation').getByRole('link', { name: t.title, exact: true })
  await open(page, info, 'supervisor')
  await expect(link).toBeVisible()
  await expect(link).toHaveAttribute('aria-current', 'page')
  await open(page, info, 'analyst', '/app/competitors')
  await expect(page.getByRole('navigation').getByRole('link').first()).toBeVisible()
  await expect(link).toHaveCount(0)
})

test('a Field Supervisor who opens the app lands on it', async ({ page }, info) => {
  await open(page, info, 'supervisor', '/app')
  await expect(page).toHaveURL(new RegExp(`/${localeOf(info)}/app/my-area$`))
  await expect(heading(page, words(info).title)).toBeVisible()
})

test('everyone else who opens the app stays on the dashboard', async ({ page }, info) => {
  await open(page, info, 'analyst', '/app')
  await expect(page).toHaveURL(new RegExp(`/${localeOf(info)}/app$`))
})

// ---------------------------------------------------------------------------
// What it shows
// ---------------------------------------------------------------------------

test('regions are grouped by what the person may do there', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'supervisor')
  await expect(heading(page, t.title)).toBeVisible()
  await expect(page.getByText(t.count)).toBeVisible()
  await expect(page.getByText(t.includes)).toBeVisible()
  const main = page.getByRole('main')
  const group = (name: string) =>
    main
      .locator('section')
      .filter({ has: page.getByRole('heading', { name, exact: true }) })
      .getByRole('listitem')
  await expect(group(t.submit)).toHaveText(t.regions.submit)
  await expect(group(t.view)).toHaveText(t.regions.view)
  // Names, never the ids behind them.
  await expect(main).not.toContainText('eeeeeeee-')
})

test('without a region it says who to ask', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'unassigned')
  await expect(page.getByRole('heading', { name: t.none })).toBeVisible()
  await expect(page.getByText(t.ask)).toBeVisible()
  await expect(page.getByRole('main').getByRole('listitem')).toHaveCount(0)
})

test('regions that do not load are not shown as none', async ({ page }, info) => {
  const t = words(info)
  await open(page, info, 'dropped')
  await expect(page.getByRole('heading', { name: t.broken })).toBeVisible()
  await expect(page.getByText(t.none)).toHaveCount(0)
  await expect(
    page.getByRole('button', { name: t.again }).or(page.getByRole('link', { name: t.again }))
  ).toBeVisible()
})

test('it works at phone width, in both themes', async ({ page }, info) => {
  const t = words(info)
  await page.setViewportSize({ width: 390, height: 844 })
  await open(page, info, 'supervisor')
  await expect(heading(page, t.title)).toBeVisible()
  const overflow = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(await overflow()).toBe(0)

  // Closed until asked for, then it holds the way back to this page.
  const link = page.getByRole('link', { name: t.title, exact: true })
  await expect(link).toBeHidden()
  await page.getByText(t.menu, { exact: true }).click()
  await expect(link).toBeVisible()
  expect(await overflow()).toBe(0)
  await page.keyboard.press('Escape')
  await expect(link).toBeHidden()
  await page.getByText(t.menu, { exact: true }).click()
  await expect(link).toBeVisible()

  for (const theme of ['dark', 'light']) {
    await page.evaluate((name) => {
      document.documentElement.dataset.theme = name
    }, theme)
    const { violations } = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'])
      .analyze()
    expect(violations, theme).toEqual([])
  }
})

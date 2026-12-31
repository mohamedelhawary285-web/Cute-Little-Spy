import { expect, type Locator, type Page } from '@playwright/test'

/**
 * The words of the approved activity log (checklists/design-approvals.md, T089)
 * and the ways to reach its parts, for audit.spec.ts. Everything is found by
 * role, label and words. The entries are those of e2e/mock-audit.mjs.
 */

const MOCK = 'http://127.0.0.1:4010'

const en = {
  intro: 'What people changed in this team, newest first. Times are in Arabian Standard Time.',
  days: ['21 November 2026', '20 November 2026', '19 November 2026', '5 October 2026'],
  today: 'Today',
  yesterday: 'Yesterday',
  kind: 'What happened',
  groups: ['Members', 'Invitations', 'Regions and assignments', 'Records', 'Review', 'Settings'],
  from: 'From',
  to: 'To',
  show: 'Show',
  everything: 'Show everything',
  download: 'Download for Excel',
  older: 'Show older entries',
  olderBroken: 'The older entries did not load.',
  again: 'Load again',
  addedRecord: 'Added a record',
  signedIn: 'Signed in',
  erased: 'Erased person',
  regionGone: 'A region that no longer exists',
  none: 'Nothing matches',
  noneText: 'Choose another kind or a longer period.',
  empty: 'Nothing has happened yet',
  emptyText: 'Changes to members, invitations, regions and records appear here.',
  broken: 'The activity log did not load',
  brokenText: 'The connection dropped.',
  loading: 'Loading the activity log',
  period: 'The first day must not be after the last day.',
  noFile: 'The file could not be made. Try again.'
}

const ar: typeof en = {
  intro: 'ما غيّره الأشخاص في هذا الفريق، الأحدث أولًا. الأوقات حسب التوقيت العربي الرسمي.',
  days: ['21 نوفمبر 2026', '20 نوفمبر 2026', '19 نوفمبر 2026', '5 أكتوبر 2026'],
  today: 'اليوم',
  yesterday: 'أمس',
  kind: 'ما حدث',
  groups: ['الأعضاء', 'الدعوات', 'المناطق والإسناد', 'السجلات', 'المراجعة', 'الإعدادات'],
  from: 'من',
  to: 'إلى',
  show: 'إظهار',
  everything: 'عرض كل شيء',
  download: 'تنزيل لبرنامج Excel',
  older: 'عرض الأقدم',
  olderBroken: 'لم تُحمَّل الإدخالات الأقدم.',
  again: 'أعد التحميل',
  addedRecord: 'إضافة سجل',
  signedIn: 'تسجيل الدخول',
  erased: 'شخص حُذفت بياناته',
  regionGone: 'منطقة لم تعد موجودة',
  none: 'لا شيء يطابق اختيارك',
  noneText: 'اختر نوعًا آخر أو فترة أطول.',
  empty: 'لم يحدث شيء بعد',
  emptyText: 'تظهر هنا التغييرات في الأعضاء والدعوات والمناطق والسجلات.',
  broken: 'لم يُحمَّل سجل النشاط',
  brokenText: 'انقطع الاتصال.',
  loading: 'جارٍ تحميل سجل النشاط',
  period: 'يجب ألا يكون اليوم الأول بعد اليوم الأخير.',
  noFile: 'تعذّر إنشاء الملف. حاول مجددًا.'
}

export const TEXT = { en, ar }
type Words = typeof en

const REASON = 'The photo, "front", shows another product. الصورة لمنتج آخر.'

/** The first entries of the seed, newest first: time, person, what happened, detail. */
export const ENTRIES: Record<'en' | 'ar', string[][]> = {
  en: [
    [
      '14:05',
      'Sentinel Owner',
      'Changed a member’s role',
      'Sentinel Analyst, from Viewer to Analyst'
    ],
    ['13:40', 'Sentinel Admin', 'Rejected a record', `Price. Reason: “${REASON}”`],
    ['11:12', 'LCCS, automatically', 'Approved a record automatically', 'Product'],
    // Left the team, and is still named.
    ['09:30', 'Sentinel Former', 'Sent an invitation', 'Role: Field Supervisor'],
    [
      '17:22',
      'Erased person a3f91c02',
      'Removed a member',
      'Someone who is no longer in the team 5c20d7e1, Viewer'
    ],
    ['16:58', 'Erased person 07be44d1', 'Assigned a region', 'Sentinel Field, Sentinel North'],
    ['10:03', 'Sentinel Owner', 'Deleted a region', 'Sentinel Oldtown'],
    [
      '09:10',
      'Sentinel Owner',
      'Withdrew a region',
      'Sentinel Field, A region that no longer exists'
    ],
    ['09:00', 'Sentinel Owner', 'Withdrew a region', 'Sentinel Analyst, because the role changed'],
    ['08:50', 'The invited person', 'Created an account from an invitation'],
    ['08:40', 'Sentinel Admin', 'Another activity (report.exported)'],
    ['08:30', 'Sentinel Owner', 'Handed over ownership', 'To Sentinel Admin'],
    ['00:00', 'Sentinel Admin', 'Added a record', 'Branch'],
    ['23:59', 'Sentinel Admin', 'Added a record', 'Campaign'],
    ['12:00', 'Unknown person', 'Edited a region', 'Sentinel West'],
    ['11:00', 'Sentinel Owner', 'Changed automatic approval', 'Turned on']
  ],
  ar: [
    ['14:05', 'Sentinel Owner', 'تغيير دور عضو', 'Sentinel Analyst، من مشاهد إلى محلل'],
    ['13:40', 'Sentinel Admin', 'رفض سجل', `سعر. السبب: «${REASON}»`],
    ['11:12', 'LCCS، تلقائيًا', 'اعتماد سجل تلقائيًا', 'منتج'],
    ['09:30', 'Sentinel Former', 'إرسال دعوة', 'الدور: مشرف ميداني'],
    ['17:22', 'شخص حُذفت بياناته a3f91c02', 'إزالة عضو', 'شخص لم يعد في الفريق 5c20d7e1، مشاهد'],
    ['16:58', 'شخص حُذفت بياناته 07be44d1', 'إسناد منطقة', 'Sentinel Field، سينتيل الشمال'],
    ['10:03', 'Sentinel Owner', 'حذف منطقة', 'Sentinel Oldtown'],
    ['09:10', 'Sentinel Owner', 'سحب منطقة', 'Sentinel Field، منطقة لم تعد موجودة'],
    ['09:00', 'Sentinel Owner', 'سحب منطقة', 'Sentinel Analyst، بسبب تغيير الدور'],
    ['08:50', 'الشخص المدعو', 'إنشاء حساب من دعوة'],
    ['08:40', 'Sentinel Admin', 'نشاط آخر (report.exported)'],
    ['08:30', 'Sentinel Owner', 'نقل الملكية', 'إلى Sentinel Admin'],
    ['00:00', 'Sentinel Admin', 'إضافة سجل', 'فرع'],
    ['23:59', 'Sentinel Admin', 'إضافة سجل', 'حملة'],
    ['12:00', 'شخص غير معروف', 'تعديل منطقة', 'سينتيل الغرب'],
    ['11:00', 'Sentinel Owner', 'تغيير الاعتماد التلقائي', 'تفعيل']
  ]
}

const main = (page: Page) => page.getByRole('main')

/** A table on a wide page, lists on a narrow one: whichever is shown. */
export const entries = (page: Page) =>
  main(page)
    .getByRole('row')
    .or(main(page).getByRole('listitem'))
    .filter({ visible: true, hasText: /\d\d:\d\d/ })

/** The headings of the days, in order. */
export const days = (page: Page) =>
  main(page)
    .getByRole('rowheader')
    .or(main(page).getByRole('heading', { level: 2 }))
    .filter({ visible: true })

/** A link or a button of the page itself, not of the menu. */
export const link = (page: Page, name: string) => {
  const named = { name, exact: true }
  return main(page)
    .getByRole('link', named)
    .or(main(page).getByRole('button', named))
    .filter({ visible: true })
}

export const kind = (page: Page, t: Words) => main(page).getByRole('combobox', { name: t.kind })

/** Fills in what is given, leaves the rest, and applies it. */
export async function show(
  page: Page,
  t: Words,
  choice: { kind?: string; from?: string; to?: string }
) {
  if (choice.kind) await kind(page, t).selectOption({ label: choice.kind })
  if (choice.from) await page.getByLabel(t.from, { exact: true }).fill(choice.from)
  if (choice.to) await page.getByLabel(t.to, { exact: true }).fill(choice.to)
  await page.getByRole('button', { name: t.show, exact: true }).click()
}

/** Reaches a control with Tab alone. A date field takes several presses. */
export async function tabTo(page: Page, target: Locator) {
  await expect(target).toBeVisible()
  const focused = () => target.evaluate((el) => el === document.activeElement)
  for (let presses = 0; presses < 60 && !(await focused()); presses++) {
    await page.keyboard.press('Tab')
  }
  await expect(target).toBeFocused()
}

const call = (page: Page, tenant: string, path: string, method = 'GET') =>
  page.request.fetch(`${MOCK}/audit-log${path}`, { method, headers: { 'x-tenant-id': tenant } })

/** Ends the failure this team was opened with. */
export async function mend(page: Page, tenant: string) {
  expect((await call(page, tenant, '/mend', 'POST')).status()).toBe(204)
}

/** Every query the page and the download have sent for this team. */
export const asked = async (page: Page, tenant: string) =>
  (await (await call(page, tenant, '/asked')).json()) as Record<string, string>[]

/** What the API holds for a query: the ids over all pages of its list, and its file. */
export async function listed(page: Page, tenant: string, filter: Record<string, string>) {
  const query = { ...filter }
  delete query.format
  const ids: string[] = []
  let cursor: string | null = null
  do {
    const search = new URLSearchParams({ ...query, ...(cursor ? { cursor } : {}) })
    const answer = await call(page, tenant, `?${search}`)
    const body = (await answer.json()) as { items: { id: number }[]; next_cursor: string | null }
    ids.push(...body.items.map((item) => String(item.id)))
    cursor = body.next_cursor
  } while (cursor)
  const file = await call(page, tenant, `?${new URLSearchParams({ ...query, format: 'csv' })}`)
  return { ids, raw: await file.body() }
}

/** The first column of the file. No cell of the seed holds a line break. */
export const csvIds = (csv: string) =>
  csv
    .split('\r\n')
    .slice(1, -1)
    .map((line) => line.slice(0, line.indexOf(',')))

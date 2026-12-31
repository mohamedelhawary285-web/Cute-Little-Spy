import { randomUUID } from 'node:crypto'

import type { APIResponse, Locator, Page, TestInfo } from '@playwright/test'

/**
 * The words of the approved regions and assignments pages
 * (checklists/design-approvals.md, T073) and the ways to reach their parts,
 * for regions-assignments.spec.ts. Everything is found by role and name.
 */

export const REGIONS = '/app/admin/regions'
export const ASSIGNMENTS = '/app/admin/assignments'
export const INVITATIONS = '/app/admin/invitations'

const en = {
  administration: 'Administration',
  notFound: 'This page does not exist',
  regions: 'Regions',
  assignments: 'Assignments',
  myArea: 'My area',
  north: 'Sentinel North',
  middle: 'Sentinel Middle',
  alpha: 'Sentinel Alpha',
  west: 'Sentinel West',
  harbour: 'Sentinel Harbour',
  level: (n: number) => `Sentinel Level ${n}`,
  otherAlpha: 'سينتيل ألفا',
  add: 'Add a region',
  below: 'Add below',
  edit: 'Edit',
  remove: 'Delete',
  fold: (name: string) => `Show or hide what is below ${name}`,
  find: 'Find a region',
  noMatch: 'No region matches “Jeddah”',
  showAll: 'Show all',
  nameEn: 'Name in English',
  nameAr: 'Name in Arabic',
  inside: 'Inside',
  top: 'Nothing: top level',
  country: 'Country',
  addRegion: 'Add region',
  editRegion: 'Edit region',
  save: 'Save changes',
  cancel: 'Cancel',
  names: 'Enter the name in both languages.',
  taken: 'Another region is already called Sentinel West in English. Use a different name.',
  depth: 'Regions can be 8 levels deep, and this would make 9. Choose a place higher up.',
  lostSave: 'We could not confirm that the region was saved. Check the list before you try again.',
  added: (name: string, parent: string) => `${name} is added inside ${parent}.`,
  addedTop: (name: string) => `${name} is added.`,
  moveBoth:
    'Moving a region changes who covers it. Supervisors of Sentinel West will cover Sentinel Alpha, and supervisors of Sentinel Middle and Sentinel North will not.',
  moved: 'Sentinel Alpha is now inside Sentinel West.',
  ask: (name: string) => `Delete ${name}?`,
  confirmDelete: 'Delete region',
  deleted: 'Sentinel Alpha is deleted.',
  inUse:
    'Sentinel West is in use, so it cannot be deleted. Something still refers to it: a region below it, an assignment (withdrawn ones count too), a branch or market data.',
  noRegions: 'No regions yet',
  regionsBroken: 'The regions did not load',
  assignmentsBroken: 'The assignments did not load',
  again: 'Load again',
  views: ['By person', 'By region', 'Withdrawn'],
  nothing: 'No region yet, so there is nothing to work on.',
  several: 'A region can have several supervisors.',
  covered: 'Every region is covered.',
  assign: 'Assign a region',
  region: 'Region',
  what: 'What they can do there',
  submit: 'Can submit',
  view: 'View only',
  already: 'Already assigned',
  included: 'Already included',
  includes: 'Includes Sentinel Harbour, and any region added below later.',
  confirmAssign: 'Assign region',
  choose: 'Choose a region.',
  assigned: (who: string, name: string) => `${who} now covers ${name} and everything below it.`,
  hasIt: 'Sentinel Free already covers this region, so nothing was changed.',
  lostAssign:
    'We could not confirm that the region was assigned. Check the list before you try again.',
  withdraw: 'Withdraw',
  askWithdraw: (name: string) => `Withdraw ${name}?`,
  confirmWithdraw: 'Withdraw region',
  withdrawn: (who: string, name: string) => `${name} is withdrawn from ${who}.`,
  former: 'Former member',
  noneWithdrawn: 'No withdrawn assignments',
  noPeople: 'No Field Supervisors yet',
  since: 'since 1 Dec 2026',
  until: '30 Oct 2026',
  store: /store|branch/i,
  invite: 'Invite someone',
  email: 'Email',
  role: 'Role',
  roles: { viewer: 'Viewer', field: 'Field Supervisor' },
  chosen: 'Included',
  canDo: (name: string) => `What they can do in ${name}`,
  laterNote: 'No regions yet. You can send this invitation now and assign regions later.',
  send: 'Send invitation',
  sent: (to: string) => `${to} is invited. The email is on its way.`,
  regionGone: 'A region you chose no longer exists. Check the regions, then send again.',
  skipped: '1 region skipped: it no longer exists',
  sendAgain: 'Send again',
  dropped:
    'A new link is on its way to planned@invited.example. The earlier link no longer works. 1 region no longer exists, so it was left out.'
}

const ar: typeof en = {
  administration: 'الإدارة',
  notFound: 'هذه الصفحة غير موجودة',
  regions: 'المناطق',
  assignments: 'الإسناد',
  myArea: 'منطقتي',
  north: 'سينتيل الشمال',
  middle: 'سينتيل الوسط',
  alpha: 'سينتيل ألفا',
  west: 'سينتيل الغرب',
  harbour: 'سينتيل الميناء',
  level: (n: number) => `سينتيل المستوى ${n}`,
  otherAlpha: 'Sentinel Alpha',
  add: 'إضافة منطقة',
  below: 'إضافة تحتها',
  edit: 'تعديل',
  remove: 'حذف',
  fold: (name: string) => `إظهار أو إخفاء ما يندرج تحت ${name}`,
  find: 'ابحث عن منطقة',
  noMatch: 'لا توجد منطقة تطابق «Jeddah»',
  showAll: 'عرض الكل',
  nameEn: 'الاسم بالإنجليزية',
  nameAr: 'الاسم بالعربية',
  inside: 'تندرج تحت',
  top: 'لا شيء: المستوى الأعلى',
  country: 'الدولة',
  addRegion: 'إضافة المنطقة',
  editRegion: 'تعديل المنطقة',
  save: 'حفظ التغييرات',
  cancel: 'تراجع',
  names: 'أدخل الاسم باللغتين.',
  taken: 'توجد منطقة أخرى اسمها بالإنجليزية Sentinel West. استخدم اسمًا مختلفًا.',
  depth: 'يمكن أن تصل المناطق إلى 8 مستويات، وهذا يجعلها 9. اختر مكانًا أعلى.',
  lostSave: 'تعذّر التأكد من حفظ المنطقة. راجع القائمة قبل أن تحاول مجددًا.',
  added: (name: string, parent: string) => `أُضيفت ${name} تحت ${parent}.`,
  addedTop: (name: string) => `أُضيفت ${name}.`,
  moveBoth:
    'نقل المنطقة يغيّر من يغطيها. سيغطي مشرفو سينتيل الغرب منطقة سينتيل ألفا، ولن يغطيها مشرفو سينتيل الوسط وسينتيل الشمال.',
  moved: 'أصبحت سينتيل ألفا تحت سينتيل الغرب.',
  ask: (name: string) => `هل تريد حذف ${name}؟`,
  confirmDelete: 'حذف المنطقة',
  deleted: 'حُذفت سينتيل ألفا.',
  inUse:
    'سينتيل الغرب قيد الاستخدام، فلا يمكن حذفها. ما زال شيء مرتبطًا بها: منطقة تحتها، أو إسناد (حتى المسحوب)، أو فرع، أو بيانات سوق.',
  noRegions: 'لا توجد مناطق بعد',
  regionsBroken: 'لم تُحمَّل المناطق',
  assignmentsBroken: 'لم تُحمَّل الإسنادات',
  again: 'أعد التحميل',
  views: ['حسب الشخص', 'حسب المنطقة', 'المسحوبة'],
  nothing: 'لا توجد منطقة مسندة بعد، فلا شيء للعمل عليه.',
  several: 'يمكن أن يكون للمنطقة الواحدة عدة مشرفين.',
  covered: 'كل المناطق مغطاة.',
  assign: 'إسناد منطقة',
  region: 'المنطقة',
  what: 'الصلاحية في هذه المنطقة',
  submit: 'يمكنه الإرسال',
  view: 'للاطلاع فقط',
  already: 'مسندة بالفعل',
  included: 'مشمولة بالفعل',
  includes: 'تشمل سينتيل الميناء، وأي منطقة تُضاف تحتها لاحقًا.',
  confirmAssign: 'إسناد المنطقة',
  choose: 'اختر منطقة.',
  assigned: (who: string, name: string) => `يغطي ${who} الآن ${name} وجميع ما يندرج تحتها.`,
  hasIt: 'يغطي Sentinel Free هذه المنطقة بالفعل، فلم يتغير شيء.',
  lostAssign: 'تعذّر التأكد من إسناد المنطقة. راجع القائمة قبل أن تحاول مجددًا.',
  withdraw: 'سحب',
  askWithdraw: (name: string) => `هل تريد سحب ${name}؟`,
  confirmWithdraw: 'سحب المنطقة',
  withdrawn: (who: string, name: string) => `سُحبت ${name} من ${who}.`,
  former: 'عضو سابق',
  noneWithdrawn: 'لا توجد إسنادات مسحوبة',
  noPeople: 'لا يوجد مشرفون ميدانيون بعد',
  since: 'منذ 1 ديسمبر 2026',
  until: '30 أكتوبر 2026',
  store: /متجر|فرع/,
  invite: 'دعوة شخص',
  email: 'البريد الإلكتروني',
  role: 'الدور',
  roles: { viewer: 'مشاهد', field: 'مشرف ميداني' },
  chosen: 'مشمولة',
  canDo: (name: string) => `ما يمكنه فعله في ${name}`,
  laterNote: 'لا توجد مناطق بعد. يمكنك إرسال هذه الدعوة الآن وإسناد المناطق لاحقًا.',
  send: 'أرسل الدعوة',
  sent: (to: string) => `دُعي ${to}، والرسالة في طريقها إليه.`,
  regionGone: 'إحدى المناطق التي اخترتها لم تعد موجودة. راجع المناطق ثم أعد الإرسال.',
  skipped: 'جرى تخطي منطقة واحدة لأنها لم تعد موجودة',
  sendAgain: 'أعد الإرسال',
  dropped:
    'رابط جديد في طريقه إلى planned@invited.example. لم يعد الرابط السابق يعمل. منطقة واحدة لم تعد موجودة، فلم تُضمَّن.'
}

export const localeOf = (info: TestInfo) => info.project.name as 'en' | 'ar'
export const words = (info: TestInfo) => ({ en, ar })[localeOf(info)]
export const MOCK = 'http://127.0.0.1:4010'
export const FIRST = 'Sentinel Field'
export const SECOND = 'Sentinel Second'
export const FREE = 'Sentinel Free'
export const regionId = (n: number) =>
  `eeeeeeee-0000-4000-8000-0000000001${String(n).padStart(2, '0')}`

/** Opens a page as `mode` (role and shape); the same `key` is the same team. */
export async function open(
  page: Page,
  info: TestInfo,
  mode: string,
  path: string,
  key = randomUUID()
) {
  await page
    .context()
    .addCookies([
      { name: 'active-tenant', value: `${mode}-${key}`, url: info.project.use.baseURL! }
    ])
  const response = await page.goto(`/${localeOf(info)}${path}`)
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )
  return { status: response!.status(), key }
}

/** The API, as somebody else in the same team would use it. */
export const api = (page: Page, key: string, shape = 'tree') => {
  const headers = { 'x-tenant-id': `owner-${shape}-${key}` }
  return {
    /** Every page of a list. */
    list: async (path: string) => {
      const found: Record<string, unknown>[] = []
      for (let cursor: string | null = ''; cursor !== null;) {
        const answer: APIResponse = await page.request.get(`${MOCK}${path}?cursor=${cursor}`, {
          headers
        })
        const part: { items: Record<string, unknown>[]; next_cursor: string | null } =
          await answer.json()
        found.push(...part.items)
        cursor = part.next_cursor
      }
      return found
    },
    remove: (path: string) => page.request.delete(MOCK + path, { headers }),
    post: (path: string, data: unknown) => page.request.post(MOCK + path, { headers, data })
  }
}

export const heading = (page: Page, name: string) => page.getByRole('heading', { level: 1, name })
export const button = (within: Page | Locator, name: string) =>
  within.getByRole('button', { name, exact: true })
export const labelled = (page: Page, action: string, name: string) =>
  button(page, `${action}: ${name}`)
export const alert = (within: Page | Locator, text: string) =>
  within.getByRole('alert').filter({ hasText: text })
export const main = (page: Page) => page.getByRole('main')
/** The item of the tree with this name: it holds what is below it too. */
export const node = (page: Page, name: string) =>
  main(page)
    .getByRole('listitem')
    .filter({ has: page.getByText(name, { exact: true }) })
export const card = (page: Page, name: string) =>
  main(page)
    .locator('section')
    .filter({ has: page.getByRole('heading', { name }) })

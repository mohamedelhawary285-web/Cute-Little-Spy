import { randomUUID } from 'node:crypto'

import AxeBuilder from '@axe-core/playwright'
import { expect, type Locator, type Page, type TestInfo } from '@playwright/test'

/**
 * The words of the approved invitations page (checklists/design-approvals.md,
 * T035) and the ways to reach its parts, for invitations.spec.ts. Everything is
 * found by role and name. The tenant is called "Dune Coffee" in both languages,
 * because that is what the mock answers.
 */

const en = {
  status: {
    pending: 'Pending',
    accepted: 'Accepted',
    expired: 'Expired',
    revoked: 'Revoked',
    replaced: 'Replaced'
  },
  all: 'All',
  show: 'Show',
  by: 'by ',
  dates: ['26 Dec 2026', '2 Jan 2027'],
  notSent: 'Email not sent',
  erased: 'Address erased',
  older: 'Show older invitations',
  email: 'Email',
  explained: [
    'Everything, and can hand over ownership',
    'Members, invitations, settings and all data',
    'Works with all data, approves and reports',
    'Reads approved data and dashboards',
    'Records visits in the regions you choose'
  ],
  language: 'Language of the email',
  regions: 'Regions',
  send: 'Send invitation',
  sending: 'Sending…',
  cancel: 'Cancel',
  close: 'Close',
  ask: 'Revoke this invitation?',
  askText: (to: string) =>
    `The link sent to ${to} stops working at once. You can invite this address again later.`,
  confirm: 'Revoke invitation',
  keep: 'Keep it',
  none: 'Nobody is invited yet',
  noneText: 'Invite a colleague by email. They choose their own password.',
  noMatch: 'No revoked invitations',
  showAll: 'Show all',
  loading: 'Loading the invitations',
  broken: 'The invitations did not load',
  brokenText: 'The connection dropped. Nothing was changed.',
  loadAgain: 'Load again',
  sent: (to: string) => `${to} is invited. The email is on its way.`,
  resent: (to: string) => `A new link is on its way to ${to}. The earlier link no longer works.`,
  revoked: (to: string) => `The invitation to ${to} is revoked. Its link no longer works.`,
  faster:
    'This invitation was already accepted, so nothing was changed. The list is up to date now.',
  badAddress: 'Enter a full email address, like name@company.com.',
  noRole: 'Choose a role.',
  invited: 'This address already has an invitation. Send that one again, or revoke it first.',
  member: (to: string) => `${to} is already a member of Dune Coffee.`,
  limit:
    /Your team sent 50 invitation emails in the last hour\. You can send the next one at (\d\d:\d\d)\./,
  lost: 'We could not confirm that the invitation was sent. Check the list before you try again.'
}

const ar: typeof en = {
  status: {
    pending: 'معلّقة',
    accepted: 'مقبولة',
    expired: 'منتهية',
    revoked: 'ملغاة',
    replaced: 'مستبدلة'
  },
  all: 'الكل',
  show: 'عرض',
  by: 'المرسِل: ',
  dates: ['26 ديسمبر 2026', '2 يناير 2027'],
  notSent: 'لم تُرسل الرسالة',
  erased: 'حُذف العنوان',
  older: 'عرض الدعوات الأقدم',
  email: 'البريد الإلكتروني',
  explained: [
    'كل شيء، ويمكنه نقل الملكية',
    'الأعضاء والدعوات والإعدادات وجميع البيانات',
    'يعمل على جميع البيانات والموافقات والتقارير',
    'يطّلع على البيانات المعتمدة ولوحات المؤشرات',
    'يسجّل الزيارات في المناطق التي تختارها'
  ],
  language: 'لغة الرسالة',
  regions: 'المناطق',
  send: 'أرسل الدعوة',
  sending: 'جارٍ الإرسال…',
  cancel: 'تراجع',
  close: 'إغلاق',
  ask: 'هل تريد إلغاء هذه الدعوة؟',
  askText: (to: string) =>
    `سيتوقف الرابط المرسل إلى ${to} عن العمل فورًا. يمكنك دعوة هذا العنوان مجددًا لاحقًا.`,
  confirm: 'إلغاء الدعوة',
  keep: 'الإبقاء عليها',
  none: 'لم تدعُ أحدًا بعد',
  noneText: 'ادعُ زميلًا عبر البريد الإلكتروني، وسيختار كلمة مروره بنفسه.',
  noMatch: 'لا توجد دعوات ملغاة',
  showAll: 'عرض الكل',
  loading: 'جارٍ تحميل الدعوات',
  broken: 'لم تُحمَّل الدعوات',
  brokenText: 'انقطع الاتصال. لم يتغير شيء.',
  loadAgain: 'أعد التحميل',
  sent: (to: string) => `دُعي ${to}، والرسالة في طريقها إليه.`,
  resent: (to: string) => `رابط جديد في طريقه إلى ${to}. لم يعد الرابط السابق يعمل.`,
  revoked: (to: string) => `أُلغيت الدعوة المرسلة إلى ${to}، ولم يعد رابطها يعمل.`,
  faster: 'قُبلت هذه الدعوة من قبل، فلم يتغير شيء. القائمة محدّثة الآن.',
  badAddress: 'أدخل عنوان بريد كاملًا، مثل name@company.com.',
  noRole: 'اختر دورًا.',
  invited: 'لهذا العنوان دعوة بالفعل. أعد إرسالها، أو ألغها أولًا.',
  member: (to: string) => `${to} عضو بالفعل في Dune Coffee.`,
  limit: /أرسل فريقك 50 رسالة دعوة خلال الساعة الماضية\. يمكنك إرسال التالية الساعة (\d\d:\d\d)\./,
  lost: 'تعذّر التأكد من إرسال الدعوة. راجع القائمة قبل أن تحاول مجددًا.'
}

export const TEXT = { en, ar }

/** Also needs two words that the role checks of the spec already have. */
type Words = typeof en & { invite: string; role: string }

export const at = (name: string) => `${name}@invited.example`
/** A table on a wide page, a list on a phone: whichever is shown. */
export const entries = (page: Page) =>
  page.getByRole('row').or(page.getByRole('listitem')).filter({ visible: true })
export const rows = (page: Page) => entries(page).filter({ hasText: '@invited.example' })
export const row = (page: Page, name: string) => rows(page).filter({ hasText: at(name) })
export const action = (within: Locator, name: string) =>
  within.getByRole('button', { name: new RegExp(name) })
export const dialog = (page: Page, name: string) =>
  page.getByRole('dialog', { name }).or(page.getByRole('alertdialog', { name }))
export const notice = (page: Page, text: string) =>
  page.getByRole('status').filter({ hasText: text })

export const choose = (page: Page, name: string) => {
  const named = { name, exact: true }
  const main = page.getByRole('main')
  return main.getByRole('link', named).or(main.getByRole('button', named)).click()
}

/** Opens the dialog, and fills it in when an address and a role are given. */
export async function invite(page: Page, t: Words, to?: string, as?: string) {
  await page.getByRole('button', { name: t.invite }).first().click()
  const form = dialog(page, t.invite)
  await expect(form).toBeVisible()
  const send = form.getByRole('button', { name: t.send })
  const email = form.getByRole('textbox', { name: t.email })
  const role = (name: string) =>
    form.getByRole('group', { name: t.role }).getByRole('radio', { name: new RegExp(`^${name}`) })
  const language = (name: string) =>
    form.getByRole('group', { name: t.language }).getByRole('radio', { name })
  if (to) await email.fill(at(to))
  if (as) await role(as).check()
  return { form, send, email, role, language }
}

/** What the API holds for this page's tenant, newest first. */
export async function saved(page: Page) {
  const cookie = (await page.context().cookies()).find((c) => c.name === 'active-tenant')!
  const answer = await page.request.get('http://127.0.0.1:4010/invitations', {
    headers: { 'x-tenant-id': cookie.value }
  })
  return (await answer.json()).items as Record<string, unknown>[]
}

export const focusIsIn = (part: Locator) =>
  part.evaluate((el) => el.contains(document.activeElement))
export const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)

/** The mock says "in 24 minutes"; a page may round up to the next one. */
export async function saysWhen(message: Locator, sentence: RegExp, asked: number) {
  await expect(message).toBeVisible()
  const shown = sentence.exec((await message.innerText()).replace(/\s+/g, ' '))![1]
  const possible = []
  for (let ms = asked; ms < Date.now() + 120_000; ms += 60_000) {
    possible.push(
      new Date(ms + 24 * 60_000).toLocaleTimeString('en-GB', {
        timeZone: 'Asia/Riyadh',
        hour: '2-digit',
        minute: '2-digit'
      })
    )
  }
  expect(possible).toContain(shown)
}

/** WCAG 2.2 A and AA. Without tags axe leaves out its rule for the size of targets. */
export const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']

/** Colours between two themes would be measured as faults. An endless spinner is not waited for. */
const settled = (page: Page) =>
  page.waitForFunction(() =>
    document
      .getAnimations()
      .every(
        (one) => one.playState !== 'running' || one.effect?.getComputedTiming().endTime === Infinity
      )
  )

export async function isAccessible(page: Page, where: string, tags?: string[]) {
  for (const theme of ['dark', 'light']) {
    await page.evaluate((name) => {
      document.documentElement.dataset.theme = name
    }, theme)
    await settled(page)
    const scan = async () => {
      const axe = new AxeBuilder({ page })
      const { violations } = await (tags ? axe.withTags(tags) : axe).analyze()
      return violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? ''))
    }
    let bad = await scan()
    // `next dev` can take the title away for 300 ms while it refreshes a page after a
    // change. A page that never has one fails here.
    if (bad.some((v) => v.id === 'document-title')) {
      await expect(page, `${where}, ${theme}: a title`).toHaveTitle(/\S/)
      bad = await scan()
    }
    expect(bad, `${where}, ${theme}`).toEqual([])
  }
}

/** Both themes on a phone and on a wide page, each time with `shown` in sight. */
export async function meetsWcag(page: Page, where: string, shown: Locator) {
  for (const size of [
    { width: 390, height: 844 },
    { width: 1280, height: 860 }
  ]) {
    const here = `${where}, ${size.width} wide`
    await page.setViewportSize(size)
    await expect(shown, here).toBeVisible()
    expect(await overflow(page), here).toBe(0)
    await isAccessible(page, here, WCAG)
  }
}

export const PATH = '/app/admin/invitations'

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
export const localeOf = (info: TestInfo) => info.project.name as 'en' | 'ar'
export const words = (info: TestInfo) => WORDS[localeOf(info)]

/** Opens a page as a person of the mock's `mode`, in a tenant of their own. */
export async function open(page: Page, info: TestInfo, mode: string, path = PATH) {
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

export const heading = (page: Page, name: string) => page.getByRole('heading', { level: 1, name })

/** The words of the page and those of its parts. */
export const all = (info: TestInfo) => ({ ...words(info), ...TEXT[localeOf(info)] })

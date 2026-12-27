import { randomBytes } from 'node:crypto'

import { expect, test, type Browser, type Page, type TestInfo } from '@playwright/test'

import {
  established,
  freshTeam,
  holdPasswordEmails,
  invitation,
  joined,
  leaveAcme,
  newAddress,
  releasePasswordEmails,
  removeTeam,
  spendLinkTries,
  teamId,
  traces
} from './invitations'
import { forgetTries, link, PASSWORD } from './people'

/**
 * Joining a team with an invitation, as a person does it (spec 002 T051;
 * story 3; FR-023 to FR-031). Real GoTrue, real API, production build, in both
 * languages. The words are the approved ones of T048.
 *
 * Run through `pnpm e2e:prod`. No email is sent and none is read: invitation
 * links come from `invitations.ts` and password links from `people.ts`.
 */

const VISITOR_HEADER = process.env.E2E_PROD_CLIENT_ADDRESS_HEADER ?? ''
test.skip(!process.env.E2E_PROD_API_BASE_URL || !VISITOR_HEADER, 'run through `pnpm e2e:prod`')

const WORDS = {
  en: {
    accept: 'Accept invitation',
    open: 'You are invited to a team',
    checkEmail: 'Check your email',
    again: 'Send it again',
    otherDevice: 'On another phone or computer, open the invitation email again instead.',
    signInFirst: 'Sign in to accept',
    comeBack: 'Sign in to accept your invitation. You go back to it afterwards.',
    signIn: 'Sign in',
    email: 'Email',
    password: 'Password',
    go: 'Continue',
    newPassword: 'New password',
    save: 'Save password',
    askName: 'What is your name?',
    name: 'Your name',
    nameEmpty: 'Enter your name.',
    ready: 'Accept your invitation',
    signedInAs: 'Signed in as',
    unusable: 'This invitation cannot be used',
    changePerson: 'Sign out and try again',
    noLink: 'Open the link in your invitation email',
    noScript: 'This page needs JavaScript',
    tooMany: 'Too many tries.'
  },
  ar: {
    accept: 'قبول الدعوة',
    open: 'أنت مدعو إلى فريق',
    checkEmail: 'تحقق من بريدك الإلكتروني',
    again: 'أعد الإرسال',
    otherDevice: 'أما على هاتف أو حاسوب آخر، فافتح رسالة الدعوة مجددًا.',
    signInFirst: 'سجّل الدخول لقبول الدعوة',
    comeBack: 'سجّل الدخول لقبول دعوتك. ستعود إليها بعد ذلك.',
    signIn: 'تسجيل الدخول',
    email: 'البريد الإلكتروني',
    password: 'كلمة المرور',
    go: 'متابعة',
    newPassword: 'كلمة المرور الجديدة',
    save: 'احفظ كلمة المرور',
    askName: 'ما اسمك؟',
    name: 'اسمك',
    nameEmpty: 'أدخل اسمك.',
    ready: 'اقبل دعوتك',
    signedInAs: 'مسجّل الدخول:',
    unusable: 'لا يمكن استخدام هذه الدعوة',
    changePerson: 'سجّل الخروج وحاول مجددًا',
    noLink: 'افتح الرابط في رسالة الدعوة',
    noScript: 'تحتاج هذه الصفحة إلى JavaScript',
    tooMany: 'محاولات كثيرة.'
  }
}
const PAGE = '/invite/accept'
type Locale = 'en' | 'ar'
const localeOf = (info: TestInfo) => info.project.name as Locale
const words = (info: TestInfo) => WORDS[localeOf(info)]

const visitors = new Map<Page, string>()
const addresses: string[] = []
let team = ''

/** Each browser is a visitor of its own, so no test uses up another's tries. */
async function asNewVisitor(page: Page) {
  const raw = `2001:db8::${randomBytes(2).toString('hex')}:${randomBytes(2).toString('hex')}`
  // The API counts the address in its normal form.
  const visitor = new URL(`http://[${raw}]`).hostname.slice(1, -1)
  visitors.set(page, visitor)
  await page.context().setExtraHTTPHeaders({ [VISITOR_HEADER]: visitor })
}
async function newDevice(browser: Browser, info: TestInfo, javaScriptEnabled = true) {
  const context = await browser.newContext({ baseURL: info.project.use.baseURL, javaScriptEnabled })
  const page = await context.newPage()
  await asNewVisitor(page)
  return page
}
async function open(page: Page, path: string) {
  // From an empty page: a new fragment alone would not load the page again.
  await page.goto('about:blank')
  const response = await page.goto(path)
  expect(response!.status(), 'the page exists').toBeLessThan(400)
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )
  return response!
}
const openInvitation = (page: Page, info: TestInfo, token: string) =>
  open(page, `/${localeOf(info)}${PAGE}#token=${token}`)
const isAt = (page: Page, info: TestInfo, path: string) =>
  expect(page).toHaveURL((url) => url.pathname === `/${localeOf(info)}${path}`)
const heading = (page: Page, name: string) =>
  page.getByRole('heading', { level: 1, name, exact: true })
const press = (page: Page, name: string) =>
  page
    .getByRole('button', { name, exact: true })
    .or(page.getByRole('link', { name, exact: true }))
    .click()
const invitationCookie = async (page: Page) =>
  (await page.context().cookies()).find((cookie) => cookie.name === 'invite')

async function fillAndSignIn(page: Page, info: TestInfo, email: string) {
  const t = words(info)
  addresses.push(email)
  await page.getByLabel(t.email, { exact: true }).fill(email)
  await page.getByLabel(t.password, { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: t.signIn, exact: true }).click()
}
/** The password email, opened and used as far as the saved password. */
async function choosePassword(page: Page, info: TestInfo, email: string) {
  const t = words(info)
  await open(page, `/${localeOf(info)}/auth/confirm?token_hash=${link(email)}&type=recovery`)
  await page.getByRole('button', { name: t.go, exact: true }).click()
  await isAt(page, info, '/reset-password')
  await page
    .getByLabel(t.newPassword, { exact: true })
    .fill(`fresh-beans-${randomBytes(4).toString('hex')}-1`)
  await page.getByRole('button', { name: t.save, exact: true }).click()
}
/** From "accept your invitation" to the team, for somebody without a name. */
async function acceptWithName(page: Page, info: TestInfo, name: string) {
  const t = words(info)
  await expect(heading(page, t.ready)).toBeVisible()
  await press(page, t.accept)
  await expect(heading(page, t.askName)).toBeVisible()
  await page.getByLabel(t.name, { exact: true }).fill(name)
  await press(page, t.accept)
}
async function isInTheTeam(page: Page, info: TestInfo) {
  await isAt(page, info, '/app')
  // The page has loaded, and it is this team's, not one they were in before.
  await expect(page.getByRole('main')).toBeVisible()
  const cookies = await page.context().cookies()
  expect(cookies.find((cookie) => cookie.name === 'active-tenant')?.value).toBe(
    teamId(localeOf(info))
  )
  expect(await invitationCookie(page), 'the used secret is gone').toBeUndefined()
}

test.beforeAll(({}, info) => {
  team = freshTeam(localeOf(info))
  holdPasswordEmails(localeOf(info))
})
test.beforeEach(({ page }) => asNewVisitor(page))
test.afterAll(({}, info) => {
  forgetTries(addresses, [...visitors.values()])
  leaveAcme(localeOf(info))
  removeTeam(localeOf(info))
  releasePasswordEmails(localeOf(info))
})

test('a new person chooses a password, gives a name and is in the team', async ({
  page
}, info) => {
  const t = words(info)
  const email = newAddress(localeOf(info))
  const token = invitation(email, localeOf(info))
  const asked: string[] = []
  page.on('request', (request) => {
    // The fragment stays in the browser; everything else reaches a server.
    asked.push(request.url().split('#')[0] + JSON.stringify(request.headers()))
  })

  await openInvitation(page, info, token)
  await expect(heading(page, t.open)).toBeVisible()
  await expect.poll(() => page.url()).not.toContain(token)
  await press(page, t.accept)
  await expect(heading(page, t.checkEmail)).toBeVisible()
  await expect(page.getByRole('main')).toContainText(t.otherDevice)
  await expect(page.getByRole('main')).not.toContainText(email)
  await press(page, t.again)
  await expect(heading(page, t.checkEmail)).toBeVisible()
  expect(joined(email, localeOf(info))).toBe('')

  await choosePassword(page, info, email)
  await isAt(page, info, PAGE)
  await expect(heading(page, t.ready)).toBeVisible()
  await expect(page.getByText(t.signedInAs)).toContainText(email)
  await press(page, t.accept)
  await expect(heading(page, t.askName)).toBeVisible()
  await press(page, t.accept)
  await expect(page.getByText(t.nameEmpty, { exact: true })).toBeVisible()
  await page.getByLabel(t.name, { exact: true }).fill('  منى Adel ')
  await press(page, t.accept)
  await isInTheTeam(page, info)
  expect(joined(email, localeOf(info))).toBe('viewer|منى Adel')

  // The secret was in no address, no referrer and no other header but the cookie's.
  const leaks = asked.filter((line) => line.replace(/"cookie":"[^"]*"/g, '').includes(token))
  expect(leaks).toEqual([])

  // The same link a second time.
  await openInvitation(page, info, token)
  await press(page, t.accept)
  await expect(heading(page, t.unusable)).toBeVisible()
})

test('a person with an account signs in and comes straight back', async ({ page }, info) => {
  const t = words(info)
  const email = established('known', localeOf(info))
  await openInvitation(page, info, invitation(email, localeOf(info)))
  await press(page, t.accept)
  await expect(heading(page, t.signInFirst)).toBeVisible()
  await expect(page.getByRole('main')).not.toContainText(email)
  await press(page, t.signIn)
  await isAt(page, info, '/sign-in')
  await expect(page.getByText(t.comeBack)).toBeVisible()
  await fillAndSignIn(page, info, email)

  await isAt(page, info, PAGE)
  await expect(heading(page, t.ready)).toBeVisible()
  await press(page, t.accept)
  // In the team they joined, although they were in another one before (FR-031).
  await isInTheTeam(page, info)
  expect(joined(email, localeOf(info))).toBe('viewer|Test Person')
})

test('signed in with another address: nothing happens until they change', async ({
  page
}, info) => {
  const t = words(info)
  const other = established('other', localeOf(info))
  const right = established('right', localeOf(info))
  const token = invitation(right, localeOf(info))
  await open(page, `/${localeOf(info)}/sign-in`)
  await fillAndSignIn(page, info, other)
  await isAt(page, info, '/app')

  await openInvitation(page, info, token)
  await expect(page.getByText(t.signedInAs)).toContainText(other)
  await press(page, t.accept)
  await expect(heading(page, t.unusable)).toBeVisible()
  await expect(page.getByRole('main')).not.toContainText(right)
  expect(joined(other, localeOf(info)) + joined(right, localeOf(info))).toBe('')

  // Signing out here keeps the invitation, so the email is not needed again.
  await press(page, t.changePerson)
  await expect(heading(page, t.open)).toBeVisible()
  await press(page, t.accept)
  await press(page, t.signIn)
  await fillAndSignIn(page, info, right)
  await expect(page.getByText(t.signedInAs)).toContainText(right)
  await press(page, t.accept)
  await isInTheTeam(page, info)
  expect(joined(right, localeOf(info))).toBe('viewer|Test Person')
})

test('after an invitation was sent again only the new link works', async ({ page }, info) => {
  const t = words(info)
  const email = established('resent', localeOf(info))
  const old = invitation(email, localeOf(info))
  const fresh = invitation(email, localeOf(info))

  await openInvitation(page, info, old)
  await press(page, t.accept)
  await expect(heading(page, t.unusable)).toBeVisible()
  // The new link takes the place of the stored old one.
  await openInvitation(page, info, fresh)
  await expect(heading(page, t.open)).toBeVisible()
  await press(page, t.accept)
  await expect(heading(page, t.signInFirst)).toBeVisible()
  await press(page, t.signIn)
  await fillAndSignIn(page, info, email)
  await press(page, t.accept)
  await isInTheTeam(page, info)
})

test('opening the link changes nothing', async ({ page, browser }, info) => {
  const t = words(info)
  const token = invitation(newAddress(localeOf(info)), localeOf(info))
  const before = traces(token)

  const response = await openInvitation(page, info, token)
  expect(response.headers()['referrer-policy']).toBe('no-referrer')
  expect(response.headers()['cache-control']).toContain('no-store')
  await expect(heading(page, t.open)).toBeVisible()
  await expect.poll(() => invitationCookie(page)).toBeDefined()
  const cookie = (await invitationCookie(page))!
  expect(cookie).toMatchObject({ httpOnly: true, secure: true, sameSite: 'Lax' })
  expect(cookie.expires - Date.now() / 1000).toBeLessThanOrEqual(24 * 3600)
  // It is still there after a reload, without the secret in the address.
  await open(page, `/${localeOf(info)}${PAGE}`)
  await expect(heading(page, t.open)).toBeVisible()
  // The page does not say which team it is.
  await expect(page.getByRole('main')).not.toContainText(team)

  const plain = await newDevice(browser, info, false)
  await plain.goto(`/${localeOf(info)}${PAGE}#token=${token}`)
  await expect(plain.getByText(t.noScript)).toBeVisible()
  await plain.context().close()

  expect(traces(token)).toBe(before)
})

test('the password email is opened in another browser', async ({ page, browser }, info) => {
  const t = words(info)
  const email = newAddress(localeOf(info))
  const token = invitation(email, localeOf(info))
  await openInvitation(page, info, token)
  await press(page, t.accept)
  await expect(heading(page, t.checkEmail)).toBeVisible()

  const phone = await newDevice(browser, info)
  await choosePassword(phone, info, email)
  // This browser never saw the invitation, so it says what to open.
  await isAt(phone, info, PAGE)
  await expect(heading(phone, t.noLink)).toBeVisible()
  await openInvitation(phone, info, token)
  await acceptWithName(phone, info, 'Phone Person')
  await isInTheTeam(phone, info)
  expect(joined(email, localeOf(info))).toBe('viewer|Phone Person')
  await phone.context().close()
})

test('without a link the page asks for the email', async ({ page }, info) => {
  await open(page, `/${localeOf(info)}${PAGE}`)
  await expect(heading(page, words(info).noLink)).toBeVisible()
  await expect(page.getByRole('button', { name: words(info).accept, exact: true })).toHaveCount(0)
})

test('after too many tries it says when to come back', async ({ page }, info) => {
  const t = words(info)
  const token = invitation(newAddress(localeOf(info)), localeOf(info))
  const before = traces(token)
  spendLinkTries(visitors.get(page)!)
  await openInvitation(page, info, token)
  await press(page, t.accept)
  // Next's route announcer is an alert too, and always empty.
  const alert = page.getByRole('alert').filter({ hasText: /\S/ })
  await expect(alert).toContainText(t.tooMany)
  await expect(alert).toContainText(/\d{1,2}:\d{2}/)
  expect(traces(token)).toBe(before)
})

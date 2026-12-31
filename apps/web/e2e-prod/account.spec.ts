import { randomBytes } from 'node:crypto'

import { expect, test, type Browser, type Page, type TestInfo } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }
import {
  forgetTries,
  link,
  PASSWORD,
  person,
  removeMemberships,
  sessionCount,
  spendTries
} from './people'

/**
 * Signing in and out, as a person does it (spec 002 T016; story 1, scenarios 1
 * to 9; FR-006 to FR-013, FR-046). Real GoTrue, real API, production build, in
 * both languages. Scenario 10 is T020's.
 *
 * Run through `pnpm e2e:prod`. No email is sent and none is read: links come
 * from `people.ts`. That the emails point at our page is checked in
 * `apps/api/tests/test_auth_confirm.py`; that they arrive is not checked here.
 */

const VISITOR_HEADER = process.env.E2E_PROD_CLIENT_ADDRESS_HEADER ?? ''
test.skip(!process.env.E2E_PROD_API_BASE_URL || !VISITOR_HEADER, 'run through `pnpm e2e:prod`')

const WORDS = {
  en: {
    signIn: 'Sign in',
    email: 'Email',
    password: 'Password',
    newPassword: 'New password',
    credentials: 'The email or password is not right.',
    tooMany: 'Too many tries.',
    emailLink: 'Email me a link instead',
    forgot: 'Forgot your password?',
    send: 'Send the link',
    sent: 'Check your email',
    finish: 'Finish signing in',
    setNew: 'Set a new password',
    go: 'Continue',
    choose: 'Choose a new password',
    save: 'Save password',
    dead: 'This link no longer works',
    another: 'Send a new link',
    back: 'Sign in to continue. You will go back to the page you opened.',
    signOut: 'Sign out',
    noTeam: 'You are not in a team yet',
    suspended: 'Dormant Co is suspended',
    team: 'Choose a team',
    myArea: 'My area'
  },
  ar: {
    signIn: 'تسجيل الدخول',
    email: 'البريد الإلكتروني',
    password: 'كلمة المرور',
    newPassword: 'كلمة المرور الجديدة',
    credentials: 'البريد الإلكتروني أو كلمة المرور غير صحيحة.',
    tooMany: 'محاولات كثيرة.',
    emailLink: 'أرسل لي رابطًا بدلًا من ذلك',
    forgot: 'نسيت كلمة المرور؟',
    send: 'أرسل الرابط',
    sent: 'تحقق من بريدك الإلكتروني',
    finish: 'أكمل تسجيل الدخول',
    setNew: 'تعيين كلمة مرور جديدة',
    go: 'متابعة',
    choose: 'اختر كلمة مرور جديدة',
    save: 'احفظ كلمة المرور',
    dead: 'لم يعد هذا الرابط يعمل',
    another: 'أرسل رابطًا جديدًا',
    back: 'سجّل الدخول للمتابعة. ستعود إلى الصفحة التي فتحتها.',
    signOut: 'تسجيل الخروج',
    noTeam: 'لست ضمن أي فريق بعد',
    suspended: 'فريق Dormant Co موقوف',
    team: 'اختر الفريق',
    myArea: 'منطقتي'
  }
}
type Locale = 'en' | 'ar'
const localeOf = (info: TestInfo) => info.project.name as Locale
const words = (info: TestInfo) => WORDS[localeOf(info)]
const shell = (info: TestInfo) => (localeOf(info) === 'ar' ? ar : en).Shell
/** People of this spec, one per language: the two projects may run together. */
const mail = (name: string, info: TestInfo) => `${name}-${localeOf(info)}@account.example`

const visitors: string[] = []
const addresses: string[] = []

/** Each browser is a visitor of its own, so no test uses up another's tries. */
async function asNewVisitor(page: Page) {
  const visitor = `2001:db8::${randomBytes(2).toString('hex')}:${randomBytes(2).toString('hex')}`
  // The API counts the address in its normal form.
  const normal = new URL(`http://[${visitor}]`).hostname.slice(1, -1)
  visitors.push(normal)
  await page.context().setExtraHTTPHeaders({ [VISITOR_HEADER]: normal })
}
async function newDevice(browser: Browser, info: TestInfo): Promise<Page> {
  const context = await browser.newContext({ baseURL: info.project.use.baseURL })
  const page = await context.newPage()
  await asNewVisitor(page)
  return page
}

async function open(page: Page, path: string) {
  const response = await page.goto(path)
  expect(response!.status(), `${path} exists`).toBeLessThan(400)
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )
  return response!
}
async function fillAndSignIn(page: Page, info: TestInfo, email: string, password = PASSWORD) {
  const t = words(info)
  addresses.push(email)
  await page.getByLabel(t.email, { exact: true }).fill(email)
  await page.getByLabel(t.password, { exact: true }).fill(password)
  await page.getByRole('button', { name: t.signIn, exact: true }).click()
}
async function signIn(page: Page, info: TestInfo, email: string, password = PASSWORD) {
  await open(page, `/${localeOf(info)}/sign-in`)
  await fillAndSignIn(page, info, email, password)
}
const isAt = (page: Page, info: TestInfo, path: string) =>
  expect(page).toHaveURL((url) => url.pathname === `/${localeOf(info)}${path}`)
const heading = (page: Page, name: string) => page.getByRole('heading', { level: 1, name })
/** Next's route announcer is an alert too, and always empty. */
const alert = (page: Page) => page.getByRole('alert').filter({ hasText: /\S/ })
const confirmUrl = (info: TestInfo, hash: string, type: 'email' | 'recovery') =>
  `/${localeOf(info)}/auth/confirm?token_hash=${hash}&type=${type}`

test.beforeEach(({ page }) => asNewVisitor(page))
test.afterAll(({}, info) => {
  forgetTries(addresses, visitors)
  removeMemberships(info.project.name)
})

test('sc.1: the right password opens the first page of the tenant', async ({ page }, info) => {
  await signIn(page, info, 'viewer@acme.example')
  await isAt(page, info, '/app')
  await expect(page.getByRole('navigation', { name: shell(info).main })).toBeVisible()
  // The start page now leads into the app (FR-012).
  await page.goto(`/${localeOf(info)}`)
  await isAt(page, info, '/app')
})

test('the session is out of reach of scripts, and no site may frame the app', async ({
  page
}, info) => {
  await signIn(page, info, person(mail('protected', info), 'acme'))
  await isAt(page, info, '/app')
  const session = (await page.context().cookies()).filter((cookie) => cookie.name.startsWith('sb-'))
  expect(session.length).toBeGreaterThan(0)
  for (const cookie of session) {
    expect(cookie, cookie.name).toMatchObject({ httpOnly: true, secure: true, sameSite: 'Lax' })
  }
  expect(await page.evaluate(() => document.cookie)).not.toContain('sb-')

  const sent = (await page.reload())!.headers()
  const rules = sent['content-security-policy']!.split(';').map((rule) => rule.trim())
  expect(rules.filter((rule) => rule.startsWith('frame-ancestors'))).toEqual([
    "frame-ancestors 'none'"
  ])
  expect(sent['x-content-type-options']).toBe('nosniff')
})

test('sc.1: a Field Supervisor lands on My area', async ({ page }, info) => {
  await signIn(page, info, 'supervisor@acme.example')
  await isAt(page, info, '/app/my-area')
  await expect(heading(page, words(info).myArea)).toBeVisible()
  await expect(page.getByText(localeOf(info) === 'ar' ? 'المملكة' : 'Kingdom')).toBeVisible()
})

test('sc.1: a member of two teams chooses one', async ({ page }, info) => {
  await signIn(page, info, 'dual@acme.example')
  await isAt(page, info, '/choose-tenant')
  await expect(heading(page, words(info).team)).toBeVisible()
  const team = /Globex Trading/
  await page
    .getByRole('link', { name: team })
    .or(page.getByRole('button', { name: team }))
    .click()
  await isAt(page, info, '/app')
})

test('sc.2: a wrong password and an unknown address look the same', async ({ page }, info) => {
  const said: string[] = []
  for (const email of [mail('known', info), mail('ghost', info)]) {
    if (email.startsWith('known')) person(email)
    await signIn(page, info, email, 'not-the-password-1')
    await expect(alert(page)).toHaveText(words(info).credentials)
    await isAt(page, info, '/sign-in')
    said.push((await page.getByRole('main').innerText()).trim())
  }
  expect(said[0]).toBe(said[1])
})

test('sc.3: asking for a link never says who has an account', async ({ page }, info) => {
  const t = words(info)
  const known = person(mail('known', info))
  const ghost = mail('ghost', info)
  for (const way of [t.emailLink, t.forgot]) {
    const said: string[] = []
    for (const email of [known, ghost]) {
      // A link was sent this minute, so GoTrue sends no email for this request.
      if (email === known) link(known)
      addresses.push(email)
      await open(page, `/${localeOf(info)}/sign-in`)
      if (way === t.forgot) {
        await page.getByRole('link', { name: way }).click()
        // Both pages have an email field: wait for the new one.
        await expect(page.getByRole('button', { name: t.send })).toBeVisible()
      }
      await page.getByLabel(t.email, { exact: true }).fill(email)
      await page.getByRole('button', { name: way === t.forgot ? t.send : way }).click()
      await expect(heading(page, t.sent)).toBeVisible()
      said.push((await page.getByRole('main').innerText()).replaceAll(email, '…').trim())
    }
    expect(said[0]).toBe(said[1])
  }
})

test('sc.4: an email link works once, and only when the button is pressed', async ({
  page,
  browser
}, info) => {
  const t = words(info)
  const hash = link(person(mail('link', info), 'acme'))
  const url = confirmUrl(info, hash, 'email')

  // An email scanner opens the address; that must not use the link up.
  const scanner = await newDevice(browser, info)
  await open(scanner, url)
  await scanner.context().close()

  const response = await open(page, url)
  expect(response.headers()['referrer-policy']).toBe('no-referrer')
  await expect(heading(page, t.finish)).toBeVisible()
  await page.getByRole('button', { name: t.signIn, exact: true }).click()
  await isAt(page, info, '/app')
  expect(page.url()).not.toContain(hash)

  const other = await newDevice(browser, info)
  await open(other, url)
  await other.getByRole('button', { name: t.signIn, exact: true }).click()
  await expect(other.getByRole('heading', { name: t.dead })).toBeVisible()
  await expect(other.getByRole('button', { name: t.another })).toBeVisible()
  await other.goto(`/${localeOf(info)}/app`)
  await isAt(other, info, '/sign-in')
  await other.context().close()
})

test('sc.4: an email link older than an hour signs nobody in', async ({ page }, info) => {
  const t = words(info)
  await open(page, confirmUrl(info, link(person(mail('link', info), 'acme'), 61), 'email'))
  await page.getByRole('button', { name: t.signIn, exact: true }).click()
  await expect(page.getByRole('heading', { name: t.dead })).toBeVisible()
  await expect(page.getByRole('button', { name: t.another })).toBeVisible()
  await page.goto(`/${localeOf(info)}/app`)
  await isAt(page, info, '/sign-in')
})

test('a forgotten password is replaced, and other devices are signed out', async ({
  page,
  browser
}, info) => {
  const t = words(info)
  const email = person(mail('reset', info), 'acme')
  const fresh = `fresh-beans-${randomBytes(4).toString('hex')}-1`

  const elsewhere = await newDevice(browser, info)
  await signIn(elsewhere, info, email)
  await isAt(elsewhere, info, '/app')
  await elsewhere.context().close()

  await open(page, confirmUrl(info, link(email), 'recovery'))
  await expect(heading(page, t.setNew)).toBeVisible()
  await page.getByRole('button', { name: t.go }).click()
  await isAt(page, info, '/reset-password')
  await expect(heading(page, t.choose)).toBeVisible()
  expect(sessionCount(email)).toBe(2)
  await page.getByLabel(t.newPassword, { exact: true }).fill(fresh)
  await page.getByRole('button', { name: t.save }).click()
  await isAt(page, info, '/app')
  expect(sessionCount(email)).toBe(1)

  const later = await newDevice(browser, info)
  await signIn(later, info, email)
  await expect(alert(later)).toHaveText(t.credentials)
  await fillAndSignIn(later, info, email, fresh)
  await isAt(later, info, '/app')
  await later.context().close()
})

test('sc.5: after too many tries it says when, not whether an account exists', async ({
  page
}, info) => {
  const t = words(info)
  const said: string[] = []
  for (const email of [person(mail('limit', info), 'acme'), mail('limit-ghost', info)]) {
    spendTries(email)
    // Even the right password: the refusal comes before it is checked.
    await signIn(page, info, email)
    await expect(alert(page)).toContainText(t.tooMany)
    await expect(alert(page)).toContainText(/\d{1,2}:\d{2}/)
    await isAt(page, info, '/sign-in')
    said.push((await alert(page).innerText()).replace(/\d+/g, '0'))
  }
  expect(said[0]).toBe(said[1])
})

test('sc.6: signing in returns to the page that was opened', async ({ page }, info) => {
  const path = '/app/comparison'
  await page.goto(`/${localeOf(info)}${path}?granularity=month`)
  await isAt(page, info, '/sign-in')
  await expect(page.getByText(words(info).back)).toBeVisible()
  await fillAndSignIn(page, info, 'viewer@acme.example')
  await isAt(page, info, path)
  expect(new URL(page.url()).searchParams.get('granularity')).toBe('month')
})

for (const next of ['https://evil.example/en/app', '//evil.example', '/\\evil.example']) {
  test(`sc.6: ${next} is never followed`, async ({ page, baseURL }, info) => {
    const left: string[] = []
    page.on('request', (request) => {
      if (new URL(request.url()).hostname.endsWith('evil.example')) left.push(request.url())
    })
    await open(page, `/${localeOf(info)}/sign-in?next=${encodeURIComponent(next)}`)
    await fillAndSignIn(page, info, 'viewer@acme.example')
    await isAt(page, info, '/app')
    expect(new URL(page.url()).origin).toBe(baseURL)
    expect(left).toEqual([])
  })
}

test('sc.7: after signing out, Back shows no tenant data', async ({ page }, info) => {
  await signIn(page, info, 'viewer@acme.example')
  await isAt(page, info, '/app')
  const navigation = page.getByRole('navigation', { name: shell(info).main })
  // Two pages by link: the browser keeps those in memory, not only on the server.
  await navigation.getByRole('link', { name: shell(info).competitors, exact: true }).click()
  await isAt(page, info, '/app/competitors')
  await navigation.getByRole('link', { name: shell(info).comparison, exact: true }).click()
  await isAt(page, info, '/app/comparison')

  await page.getByRole('button', { name: words(info).signOut }).click()
  await isAt(page, info, '/sign-in')
  const kept = (await page.context().cookies()).map((cookie) => cookie.name)
  expect(kept.filter((name) => name.startsWith('sb-'))).toEqual([])

  for (let step = 0; step < 2; step++) {
    await page.goBack()
    await isAt(page, info, '/sign-in')
    await expect(navigation).toHaveCount(0)
  }
  await page.goto(`/${localeOf(info)}/app`)
  await isAt(page, info, '/sign-in')
})

test('sc.8: a suspended tenant says so and shows nothing else', async ({ page }, info) => {
  await signIn(page, info, 'owner@dormant.example')
  await isAt(page, info, '/suspended')
  await expect(heading(page, words(info).suspended)).toBeVisible()
  await page.goto(`/${localeOf(info)}/app`)
  await isAt(page, info, '/suspended')
  await expect(page.getByRole('navigation', { name: shell(info).main })).toHaveCount(0)
})

test('sc.9: a person in no tenant is told what to do', async ({ page }, info) => {
  const email = person(mail('alone', info))
  await signIn(page, info, email)
  await isAt(page, info, '/no-tenant')
  await expect(heading(page, words(info).noTeam)).toBeVisible()
  await expect(page.getByRole('main')).toContainText(email)
  await expect(alert(page)).toHaveCount(0)
})

test('no page of an account or the app may be kept by a cache', async ({ page }, info) => {
  for (const path of ['/sign-in', '/forgot-password', '/auth/confirm']) {
    const headers = (await open(page, `/${localeOf(info)}${path}`)).headers()
    expect(headers['cache-control'], path).toContain('no-store')
    expect(headers['referrer-policy'], path).toBe('no-referrer')
  }
  await signIn(page, info, 'viewer@acme.example')
  await isAt(page, info, '/app')
  const headers = (await open(page, `/${localeOf(info)}/app`)).headers()
  expect(headers['cache-control']).toContain('no-store')
})

test("the logo's eyes look away from the password", async ({ page }, info) => {
  const t = words(info)
  await open(page, `/${localeOf(info)}/sign-in`)
  const eye = page.locator('[data-eye]').first()
  const height = async () => (await eye.boundingBox())!.y
  const password = page.getByLabel(t.password, { exact: true })

  // The mouse waits on the password field, below the logo: the eyes look down at it.
  await password.hover()
  await page.getByLabel(t.email, { exact: true }).focus()
  let watching = await height()
  await expect
    .poll(async () => {
      const before = watching
      watching = await height()
      return Math.abs(watching - before)
    })
    .toBeLessThan(0.01)

  await password.focus()
  await expect.poll(height).toBeLessThan(watching - 0.5)
  // Also while the password is shown.
  await page.getByRole('button', { name: shell(info) === ar.Shell ? 'إظهار' : 'Show' }).click()
  await password.focus()
  await expect.poll(height).toBeLessThan(watching - 0.5)
  await password.hover()
  await page.getByLabel(t.email, { exact: true }).focus()
  await expect.poll(height).toBeGreaterThan(watching - 0.5)
})

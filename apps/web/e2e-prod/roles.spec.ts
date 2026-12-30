import { randomBytes } from 'node:crypto'

import { expect, test, type Page, type TestInfo } from '@playwright/test'

import ar from '../messages/ar.json' with { type: 'json' }
import en from '../messages/en.json' with { type: 'json' }
import { forgetTries, PASSWORD, person, sql } from './people'

/**
 * Every role on every page of spec 002 (T096; SC-009, FR-042, FR-050): what the
 * menu offers, and what a direct request gets. Real GoTrue, real API,
 * production build, in both languages. That the API refuses each change is in
 * `apps/api/tests/test_role_matrix.py`.
 *
 * Run through `pnpm e2e:prod`.
 */

const VISITOR_HEADER = process.env.E2E_PROD_CLIENT_ADDRESS_HEADER ?? ''
test.skip(!process.env.E2E_PROD_API_BASE_URL || !VISITOR_HEADER, 'run through `pnpm e2e:prod`')

const PAGES = ['members', 'invitations', 'regions', 'assignments', 'audit'] as const
type AdminPage = (typeof PAGES)[number]

/** `contracts/ui-contract.md`, "Pages in the app", written out by hand. */
const MATRIX: Record<string, { read: readonly AdminPage[]; change: boolean }> = {
  owner: { read: PAGES, change: true },
  admin: { read: PAGES, change: true },
  analyst: { read: ['members', 'regions', 'assignments'], change: false },
  viewer: { read: [], change: false },
  field_supervisor: { read: [], change: false }
}

const localeOf = (info: TestInfo) => info.project.name as 'en' | 'ar'
const messages = (info: TestInfo) => (localeOf(info) === 'ar' ? ar : en)
const visitors: string[] = []
const addresses: string[] = []

/** A person of this run's own, in Acme, with this role. */
function memberAs(role: string, info: TestInfo): string {
  const email = person(`${role.replace('_', '-')}-${localeOf(info)}@roles.example`, 'acme')
  sql(
    `update public.memberships m set role = :'role'::app.member_role
       from auth.users u, public.tenants t
      where u.id = m.user_id and t.id = m.tenant_id and t.slug = 'acme' and u.email = :'email';`,
    { email, role }
  )
  addresses.push(email)
  return email
}

async function signIn(page: Page, info: TestInfo, email: string) {
  const t = messages(info).Account
  await page.goto(`/${localeOf(info)}/sign-in`)
  await page.waitForFunction(
    () => document.documentElement.getAttribute('data-hydrated') === 'true'
  )
  await page.getByLabel(t.email, { exact: true }).fill(email)
  await page.getByLabel(t.password, { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: t.signIn, exact: true }).click()
}

test.beforeEach(async ({ context }) => {
  const raw = `2001:db8::${randomBytes(2).toString('hex')}:${randomBytes(2).toString('hex')}`
  const visitor = new URL(`http://[${raw}]`).hostname.slice(1, -1)
  visitors.push(visitor)
  await context.setExtraHTTPHeaders({ [VISITOR_HEADER]: visitor })
})
test.afterAll(({}, info) => {
  forgetTries(addresses, visitors)
  sql(
    `delete from public.memberships
      where user_id in (select id from auth.users where email like '%-' || :'locale' || '@roles.example');`,
    { locale: localeOf(info) }
  )
})

for (const [role, { read, change }] of Object.entries(MATRIX)) {
  test(`${role}: the menu and every direct request agree with the matrix`, async ({
    page
  }, info) => {
    test.setTimeout(120_000)
    const t = messages(info)
    const base = `/${localeOf(info)}/app`
    const supervises = role === 'field_supervisor'
    await signIn(page, info, memberAs(role, info))

    // FR-046: where each role lands, which also shows that the sign-in worked.
    await expect(page).toHaveURL((url) => url.pathname === base + (supervises ? '/my-area' : ''))

    const menu = page.getByRole('navigation', { name: t.Shell.main })
    // The menu can arrive after the page does, and its Administration group is closed.
    await expect(menu).toBeVisible()
    const group = menu.getByRole('button', { name: t.Shell.administration, exact: true })
    if (read.length) await group.click()
    else await expect(group).toHaveCount(0)
    await expect
      .poll(
        () =>
          menu
            .locator(`a[href*="/app/admin/"]`)
            .evaluateAll((links) => links.map((a) => a.getAttribute('href')!.split('/').pop())),
        { message: 'the Administration group' }
      )
      .toEqual([...read])
    await expect(menu.getByRole('link', { name: t.Shell.myArea, exact: true })).toHaveCount(
      supervises ? 1 : 0
    )

    for (const name of PAGES) {
      const answer = await page.goto(`${base}/admin/${name}`)
      const heading = page.getByRole('heading', { level: 1, name: t.Admin[name].title })
      if (read.includes(name)) {
        expect(answer!.status(), name).toBe(200)
        await expect(heading).toBeVisible()
      } else {
        expect(answer!.status(), name).toBe(404)
        await expect(heading).toHaveCount(0)
      }
    }

    // What an Analyst may read, they may not change.
    for (const [name, control] of [
      ['regions', t.Admin.regions.new],
      ['assignments', t.Admin.assignments.assign]
    ] as const) {
      if (!read.includes(name)) continue
      await page.goto(`${base}/admin/${name}`)
      await expect(page.getByRole('heading', { level: 1 })).toHaveText(t.Admin[name].title)
      const button = page.getByRole('button', { name: control }).first()
      if (change) await expect(button, `${name}: ${control}`).toBeVisible()
      else await expect(button, `${name}: ${control}`).toHaveCount(0)
    }

    // No page guards a file, so it is asked for on its own.
    const file = await page.request.get(`${base}/admin/audit/download`, { maxRedirects: 0 })
    expect(file.status(), 'the download').toBe(read.includes('audit') ? 200 : 404)
    expect(/^text\/csv/.test(file.headers()['content-type'] ?? '')).toBe(read.includes('audit'))

    await page.goto(`${base}/my-area`)
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(
      // The seed's regions are not theirs: a new supervisor has none.
      supervises ? t.MyArea.none : t.MyArea.refused
    )
  })
}

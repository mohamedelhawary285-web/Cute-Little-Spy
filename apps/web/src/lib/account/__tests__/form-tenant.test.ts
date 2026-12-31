// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * A form saves into the team it was drawn for, or not at all (spec 002 T062;
 * R12, FR-041). The real save functions run here. Only the cookie, the session
 * and the network are replaced, so "nothing is saved" means that the API was
 * not called.
 */

const browser = vi.hoisted(() => ({ tenant: null as string | null, signedIn: true }))
vi.mock('server-only', () => ({}))
vi.mock('next/headers', () => ({ headers: async () => new Headers() }))
vi.mock('next/cache', () => ({ refresh: vi.fn() }))
vi.mock('next-intl/server', () => ({ getLocale: async () => 'en' }))
vi.mock('@/i18n/navigation', () => ({ redirect: vi.fn() }))
vi.mock('@/lib/auth/server', () => ({
  getServerApiContext: async () =>
    browser.signedIn
      ? { getAccessToken: async () => 'token', getTenantId: () => browser.tenant }
      : null
}))

import { invite, revoke, sendAgain } from '@/lib/admin/invitation-actions'
import {
  removeRecord,
  saveBranch,
  saveCampaign,
  saveCompetitor,
  saveOffer,
  savePicture,
  savePrice,
  saveProduct
} from '@/lib/records/actions'

import { POST } from '../../../../app/api/pictures/route'
import { apiForForm } from '../form-tenant'

const ACME = 'a0000000-0000-4000-8000-000000000001'
const DUNE = 'd0000000-0000-4000-8000-000000000002'
const ID = 'b0000000-0000-4000-8000-000000000003'
const DAY = '2026-12-01'

const send = vi.fn<typeof fetch>()
beforeEach(() => {
  browser.tenant = ACME
  browser.signedIn = true
  send
    .mockReset()
    .mockImplementation(async () =>
      Response.json({ type: '/problems/forbidden', title: 'x', status: 403 }, { status: 403 })
    )
  vi.stubGlobal('fetch', send)
})

function form(tenant: string | null, values: Record<string, string> = {}): FormData {
  const data = new FormData()
  if (tenant !== null) data.set('tenant', tenant)
  for (const [name, value] of Object.entries(values)) data.set(name, value)
  return data
}

const PRICE = { amount: '4.50', currency: 'SAR', effective_from: DAY }
const DATES = { starts_on: DAY, ends_on: '2026-12-31' }
/** Every save with a form that is right in every other way. */
const SAVES: Record<string, (tenant: string | null) => Promise<unknown>> = {
  competitor: (t) => saveCompetitor(form(t, { name: 'Dune', country: 'SA' })),
  price: (t) => savePrice(form(t, { ...PRICE, product_id: ID })),
  product: (t) => saveProduct(form(t, { name: 'Latte', sku: 'L1', company_id: ID })),
  branch: (t) => saveBranch(form(t, { name: 'Olaya', company_id: ID, region_id: ID })),
  picture: (t) => savePicture(form(t, { id: ID, alt_text: 'The shop' })),
  campaign: (t) =>
    saveCampaign(form(t, { name: 'Winter', channel: 'tv', company_id: ID, ...DATES })),
  offer: (t) =>
    saveOffer(form(t, { title: 'Two for one', company_id: ID, mechanic: 'bundle', ...DATES })),
  removal: (t) => removeRecord(form(t, { id: ID, kind: 'price' })),
  invitation: (t) => invite(form(t, { email: 'a@b.example', role: 'viewer', locale: 'en' })),
  'sending again': (t) => sendAgain(form(t, { id: ID })),
  revoking: (t) => revoke(form(t, { id: ID })),
  upload: async (t) => {
    const answer = await POST(
      new Request(`http://localhost/api/pictures${t === null ? '' : `?tenant=${t}`}`, {
        method: 'POST',
        headers: {
          'content-type': 'multipart/form-data; boundary=x',
          'sec-fetch-site': 'same-origin'
        },
        body: '--x--'
      })
    )
    return answer.json()
  }
}

describe('apiForForm', () => {
  it('gives the API of the team the form was drawn for', async () => {
    const api = await apiForForm(form(ACME))
    expect(api).toMatchObject({ tenantId: ACME })
  })

  it.each([
    ['a form from another team', () => form(DUNE)],
    ['a form that names no team', () => form(null)],
    ['an empty team', () => form('')]
  ])('refuses %s', async (_, drawn) => {
    expect(await apiForForm(drawn())).toBe('teamChanged')
  })

  it('refuses when the cookie changed after the form was drawn', async () => {
    const drawn = form(ACME)
    browser.tenant = DUNE
    expect(await apiForForm(drawn)).toBe('teamChanged')
  })

  it('refuses when the browser has no team, also for a form without one', async () => {
    browser.tenant = null
    expect(await apiForForm(form(null))).toBe('teamChanged')
    expect(await apiForForm(form(ACME))).toBe('teamChanged')
  })

  it('says when nobody is signed in', async () => {
    browser.signedIn = false
    expect(await apiForForm(form(ACME))).toBe('signedOut')
  })
})

describe.each(Object.entries(SAVES))('%s', (_, save) => {
  it('is sent for the team on the page', async () => {
    await save(ACME)
    expect(send).toHaveBeenCalled()
    for (const [input, init] of send.mock.calls) {
      expect(new Request(input, init as RequestInit).headers.get('x-tenant-id')).toBe(ACME)
    }
  })

  it.each([
    ['another team', DUNE],
    ['no team', null]
  ])('saves nothing for %s', async (_, tenant) => {
    expect(JSON.stringify(await save(tenant))).toContain('teamChanged')
    expect(send).not.toHaveBeenCalled()
  })
})

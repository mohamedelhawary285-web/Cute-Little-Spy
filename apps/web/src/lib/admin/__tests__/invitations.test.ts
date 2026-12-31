import type { Invitation } from '@cute-little-spy/api-client'
import { describe, expect, it } from 'vitest'

import ar from '../../../../messages/ar.json'
import en from '../../../../messages/en.json'
import { ApiError } from '../../api/errors'
import {
  explain,
  formatClock,
  formatDate,
  invitationsHref,
  readInvite,
  readPages,
  readStatus,
  toRow
} from '../invitations'

const RIYADH = 'Asia/Riyadh'

const saved = (more: Partial<Invitation> = {}) =>
  ({
    id: 'a2f6f0a4-0000-4000-8000-000000000001',
    email: 'omar@dune.example',
    role: 'analyst',
    status: 'pending',
    created_at: '2026-12-27T08:00:00Z',
    expires_at: '2027-01-03T08:00:00Z',
    invited_by_name: 'Noura Al-Harbi',
    email_status: 'sent',
    email_erased: false,
    pending_assignments: [],
    skipped_regions: 0,
    ...more
  }) as Invitation
const owner = { role: 'owner', locale: 'en', timezone: RIYADH } as const

describe('dates', () => {
  it('has the months of the design, in Latin digits', () => {
    const at = '2026-09-10T08:00:00Z'
    expect(formatDate('en', at, RIYADH)).toBe('10 Sep 2026')
    expect(formatDate('ar', at, RIYADH)).toBe('10 سبتمبر 2026')
  })
  it("is the day in the customer's timezone, not in UTC", () => {
    const at = '2026-12-31T21:30:00Z'
    expect(formatDate('en', at, RIYADH)).toBe('1 Jan 2027')
    expect(formatDate('en', at, 'UTC')).toBe('31 Dec 2026')
  })
  it('rounds a clock time up, so that it is never too early', () => {
    expect(formatClock('2026-12-27T07:23:01Z', RIYADH)).toBe('10:24')
    expect(formatClock('2026-12-27T07:24:00Z', RIYADH)).toBe('10:24')
    expect(formatClock('2026-12-27T21:00:00Z', RIYADH)).toBe('00:00')
  })
})

describe('a row', () => {
  it('says what the page needs', () => {
    expect(toRow(saved(), owner)).toEqual({
      planned: 0,
      regions: [],
      skipped: 0,
      id: saved().id,
      email: 'omar@dune.example',
      role: 'analyst',
      status: 'pending',
      sent: '27 Dec 2026',
      expires: '3 Jan 2027',
      by: 'Noura Al-Harbi',
      notSent: false,
      canResend: true,
      canRevoke: true
    })
    expect(toRow(saved({ email_status: 'failed' }), owner).notSent).toBe(true)
    expect(toRow(saved({ email_status: 'sending' }), owner).notSent).toBe(false)
    expect(toRow(saved({ invited_by_name: null }), owner).by).toBeNull()
  })
  it.each([
    ['pending', true, true],
    ['expired', true, false],
    ['accepted', false, false],
    ['revoked', false, false],
    ['superseded', false, false]
  ] as const)('%s offers what can still be done', (status, canResend, canRevoke) => {
    expect(toRow(saved({ status }), owner)).toMatchObject({ canResend, canRevoke })
  })
  it('gives an Admin no say over an Owner invitation', () => {
    const none = { canResend: false, canRevoke: false }
    const row = saved({ role: 'owner' })
    expect(toRow(row, { ...owner, role: 'admin' })).toMatchObject(none)
    expect(toRow(row, { ...owner, role: null })).toMatchObject(none)
    expect(toRow(row, owner)).toMatchObject({ canResend: true, canRevoke: true })
  })
  it('drops an erased address, and everything one could do with it', () => {
    const row = toRow(saved({ email_erased: true, email: 'erased-1@invalid.example' }), owner)
    expect(row).toMatchObject({ email: null, canResend: false, canRevoke: false })
    expect(JSON.stringify(row)).not.toContain('invalid.example')
  })
})

describe('the address of the page', () => {
  it('reads only what it knows', () => {
    expect(readStatus('expired')).toBe('expired')
    for (const value of ['', 'EXPIRED', 'x', ['expired'], undefined]) {
      expect(readStatus(value)).toBeNull()
    }
    expect(['3', '0', '-1', '1e3', '999', ['2', '3'], undefined].map(readPages)).toEqual([
      3, 1, 1, 1, 100, 1, 1
    ])
  })
  it('names only what is not the default', () => {
    expect(invitationsHref(null)).toBe('/app/admin/invitations')
    expect(invitationsHref('revoked')).toBe('/app/admin/invitations?status=revoked')
    expect(invitationsHref('revoked', 2)).toBe('/app/admin/invitations?status=revoked&pages=2')
  })
})

describe('the form', () => {
  const read = (values: Record<string, string>) => {
    const form = new FormData()
    for (const [name, value] of Object.entries(values)) form.set(name, value)
    return readInvite(form)
  }
  it('takes an address, a role and a language', () => {
    expect(read({ email: ' omar@dune.example ', role: 'viewer', locale: 'ar' })).toEqual({
      body: { email: 'omar@dune.example', role: 'viewer', locale: 'ar' }
    })
  })
  it('names every wrong field at once', () => {
    expect(read({ locale: 'en' })).toEqual({ problems: ['address', 'role'] })
    for (const email of ['omar@dune', 'omar', 'a b@c.d', `${'a'.repeat(320)}@b.c`]) {
      expect(read({ email, role: 'viewer', locale: 'en' })).toEqual({ problems: ['address'] })
    }
    expect(read({ email: 'a@b.c', role: 'root', locale: 'en' })).toEqual({ problems: ['role'] })
    expect(read({ email: 'a@b.c', role: 'viewer', locale: 'fr' })).toEqual({ problems: ['failed'] })
  })
})

describe('a refusal', () => {
  const refusal = (slug: string, status: number, errors?: unknown) =>
    explain(new ApiError({ type: `/problems/${slug}`, title: slug, status, errors }))

  it.each([
    ['invitation_exists', 409, 'exists'],
    ['already_member', 409, 'member'],
    ['conflict', 409, 'conflict'],
    ['not_found', 404, 'conflict'],
    ['forbidden', 403, 'forbidden'],
    ['unauthenticated', 401, 'signedOut'],
    ['unexpected', 502, 'unknown'],
    ['unexpected', 400, 'failed']
  ])('%s (%i) is %s', (slug, status, problem) => {
    expect(refusal(slug, status)).toEqual({ problems: [problem] })
  })
  it('never says that a lost answer failed', () => {
    expect(explain(new TypeError('fetch failed'))).toEqual({ problems: ['unknown'] })
  })
  it('puts a refused address at its field', () => {
    expect(refusal('validation_failed', 422, [{ field: 'email' }]).problems).toEqual(['address'])
    expect(refusal('validation_failed', 422, [null]).problems).toEqual(['failed'])
  })
  it('says when the next email can go', () => {
    const limit = { type: '/problems/rate_limited', title: '', status: 429 }
    const now = Date.parse('2026-12-27T07:00:00Z')
    expect(explain(new ApiError(limit, 1440), now).retryAt).toBe('2026-12-27T07:24:00.000Z')
    expect(explain(new ApiError(limit), now).retryAt).toBe('2026-12-27T07:01:00.000Z')
  })
})

it('has the same texts in both languages', () => {
  const names = (value: object, path = ''): string[] =>
    Object.entries(value).flatMap(([key, inner]) =>
      typeof inner === 'string' ? `${path}${key}` : names(inner, `${path}${key}.`)
    )
  expect(names(ar.Admin)).toEqual(names(en.Admin))
})

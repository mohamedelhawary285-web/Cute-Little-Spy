import { describe, expect, it } from 'vitest'

import { chooseEntry } from '../enter'

/**
 * Where a signed-in person goes (spec 002 T015; R12, FR-010, FR-040, FR-046).
 *
 * The remembered tenant is a convenience: it counts only while the person is
 * still a member of it and it is active.
 */

type Role = 'owner' | 'admin' | 'analyst' | 'viewer' | 'field_supervisor'
const member = (id: string, role: Role = 'analyst', status = 'active') => ({
  tenant_id: id,
  tenant_name: id.toUpperCase(),
  tenant_slug: id,
  tenant_status: status,
  role
})
const enter = (
  memberships: Array<ReturnType<typeof member>>,
  rest: { remembered?: string; next?: string; locale?: string } = {}
) =>
  chooseEntry({
    memberships,
    remembered: rest.remembered ?? null,
    next: rest.next ?? null,
    locale: rest.locale ?? 'en'
  })

describe('no usable tenant', () => {
  it('a person in no tenant is told so', () => {
    expect(enter([])).toEqual({ path: '/en/no-tenant', tenantId: null })
  })

  it('a person whose only tenant is suspended is told so', () => {
    expect(enter([member('dormant', 'owner', 'suspended')])).toEqual({
      path: '/en/suspended',
      tenantId: null
    })
  })

  it('a remembered or asked-for page does not open a suspended tenant', () => {
    expect(
      enter([member('dormant', 'owner', 'suspended')], {
        remembered: 'dormant',
        next: '/en/app/comparison'
      })
    ).toEqual({ path: '/en/suspended', tenantId: null })
  })

  it('all of several suspended is suspended, not a choice', () => {
    const all = [member('a', 'viewer', 'suspended'), member('b', 'viewer', 'suspended')]
    expect(enter(all).path).toBe('/en/suspended')
  })
})

describe('one usable tenant', () => {
  it.each(['owner', 'admin', 'analyst', 'viewer'] as const)('%s lands on the dashboard', (role) => {
    expect(enter([member('acme', role)])).toEqual({ path: '/en/app', tenantId: 'acme' })
  })

  it('a Field Supervisor lands on My area', () => {
    expect(enter([member('acme', 'field_supervisor')])).toEqual({
      path: '/en/app/my-area',
      tenantId: 'acme'
    })
  })

  it('a suspended second tenant does not make it a choice', () => {
    const both = [member('dormant', 'owner', 'suspended'), member('acme')]
    expect(enter(both, { remembered: 'dormant' })).toEqual({ path: '/en/app', tenantId: 'acme' })
  })

  it('a remembered tenant the person has left is forgotten', () => {
    expect(enter([member('acme')], { remembered: 'left' }).tenantId).toBe('acme')
  })
})

describe('several usable tenants', () => {
  const both = [member('acme', 'field_supervisor'), member('globex', 'viewer')]

  it('the remembered one opens, with the role held there', () => {
    expect(enter(both, { remembered: 'globex' })).toEqual({ path: '/en/app', tenantId: 'globex' })
    expect(enter(both, { remembered: 'acme' })).toEqual({
      path: '/en/app/my-area',
      tenantId: 'acme'
    })
  })

  it.each([
    ['none is remembered', both, undefined],
    ['the remembered one was left', both, 'left'],
    [
      'the remembered one is suspended',
      [...both, member('dormant', 'owner', 'suspended')],
      'dormant'
    ]
  ])('the person chooses when %s', (_, memberships, remembered) => {
    expect(enter(memberships, { remembered })).toEqual({
      path: '/en/choose-tenant',
      tenantId: null
    })
  })

  it('the asked-for page survives the choice', () => {
    const { path } = enter(both, { next: '/en/app/comparison' })
    const to = new URL(path, 'http://web.test')
    expect(to.pathname).toBe('/en/choose-tenant')
    expect(to.searchParams.get('next')).toBe('/en/app/comparison')
  })
})

describe('the page the person was going to', () => {
  it('is opened, also for a Field Supervisor', () => {
    const next = '/en/app/competitors/1/products?q=beans'
    expect(enter([member('acme')], { next }).path).toBe(next)
    expect(enter([member('acme', 'field_supervisor')], { next }).path).toBe(next)
  })

  it.each(['https://evil.example/en/app', '//evil.example', '/ar/app', '/en/sign-in'])(
    'is ignored when it is %s',
    (next) => {
      expect(enter([member('acme')], { next }).path).toBe('/en/app')
      expect(enter([member('acme', 'field_supervisor')], { next }).path).toBe('/en/app/my-area')
    }
  )
})

it('stays in the language of the address', () => {
  expect(enter([], { locale: 'ar' }).path).toBe('/ar/no-tenant')
  expect(enter([member('acme')], { locale: 'ar' }).path).toBe('/ar/app')
})

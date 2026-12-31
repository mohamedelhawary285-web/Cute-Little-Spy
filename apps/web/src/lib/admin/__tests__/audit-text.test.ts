import { existsSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'

import { createTranslator } from 'next-intl'
import { describe, expect, it } from 'vitest'

import ar from '../../../../messages/ar.json'
import en from '../../../../messages/en.json'
import {
  ACTION_GROUPS,
  actionKey,
  actionText,
  auditHref,
  clockOf,
  dayOf,
  downloadHref,
  groupByDay,
  OPERATOR_ACTIONS,
  personOf,
  readFilter,
  toQuery
} from '../audit-text'
import { GROUPS, KINDS, OPERATOR } from './audit-words'

/** The activity log without the page (spec 002 T091; US8, FR-043, FR-044). */

const RIYADH = 'Asia/Riyadh'
const LANGUAGES = [
  ['en', en, 0],
  ['ar', ar, 1]
] as const

const APPROVED = { ...Object.assign({}, ...GROUPS.map((group) => group.actions)), ...OPERATOR }

/** The API's own registry, so that a new action without words fails here. */
function registry(): string[] {
  const file = 'packages/py-core/src/py_core/domain/audit_actions.py'
  let root = process.cwd()
  while (!existsSync(join(root, file)) && dirname(root) !== root) root = dirname(root)
  const source = readFileSync(join(root, file), 'utf8')
  const set = /^AUDIT_ACTIONS\b[^{]*\{([\s\S]*?)^ {4}\}/m.exec(source)?.[1] ?? ''
  const code = set.replace(/#.*$/gm, '')
  return [...code.matchAll(/["']([a-z_]+\.[a-z_]+)["']/g)].map((found) => found[1]!)
}

/** The page's messages, untyped: they do not exist until T094. */
const messagesOf = (all: object) =>
  (all as { Admin: { audit: Record<string, Record<string, string>> } }).Admin.audit
const translator = (locale: string, messages: object) =>
  createTranslator({
    locale,
    messages: messages as Record<string, never>,
    namespace: 'Admin.audit' as never
  }) as unknown as Parameters<typeof actionText>[0]

const NOTHING = { action: null, from: null, to: null, problem: null }
const read = (search: Parameters<typeof readFilter>[0]) => readFilter(search, RIYADH)
const filter = (more: object) => ({ ...NOTHING, ...more }) as Parameters<typeof toQuery>[0]

describe('the words of the actions', () => {
  const actions = registry()

  it('finds the registry', () => {
    expect(actions.length).toBeGreaterThanOrEqual(37)
    expect(new Set(actions).size).toBe(actions.length)
    // The first and the last of the file, so that neither end was cut off.
    expect(actions).toEqual(
      expect.arrayContaining(['platform_admin.bootstrapped', 'review.bulk_approved'])
    )
  })

  it.each(LANGUAGES)('has the approved words for every action (%s)', (locale, messages, index) => {
    const t = translator(locale, messages)
    const shown = Object.fromEntries(actions.map((action) => [action, actionText(t, action)]))
    const approved = Object.fromEntries(
      actions.map((action) => [action, APPROVED[action]?.[index] ?? 'NO APPROVED WORDS'])
    )
    expect(shown).toEqual(approved)
  })

  it.each(LANGUAGES)('has the approved groups and kinds (%s)', (_locale, messages, index) => {
    const { groups, kinds } = messagesOf(messages)
    expect(groups).toEqual(
      Object.fromEntries(GROUPS.map((group) => [group.key, group.words[index]]))
    )
    expect(kinds).toEqual(
      Object.fromEntries(Object.entries(KINDS).map(([kind, words]) => [kind, words[index]]))
    )
  })

  it('offers every action or keeps it for the operator, exactly once', () => {
    expect(ACTION_GROUPS.map(({ key, actions }) => ({ key, actions: [...actions] }))).toEqual(
      GROUPS.map(({ key, actions }) => ({ key, actions: Object.keys(actions) }))
    )
    expect([...OPERATOR_ACTIONS].sort()).toEqual(Object.keys(OPERATOR).sort())
    const all = [...ACTION_GROUPS.flatMap((group) => group.actions), ...OPERATOR_ACTIONS]
    expect(all.sort()).toEqual([...actions].sort())
  })

  it('makes a message key without a dot, and none for an unknown action', () => {
    expect(actionKey('membership.role_changed')).toBe('membership_role_changed')
    expect(actionKey('session.started')).toBe('session_started')
    for (const action of ['report.exported', 'membership_removed', 'constructor', '']) {
      expect(actionKey(action), action).toBeNull()
    }
  })

  it('still shows an unknown action, with its code', () => {
    expect(actionText(translator('en', en), 'report.exported')).toBe(
      'Another activity (report.exported)'
    )
    expect(actionText(translator('ar', ar), 'report.exported')).toBe('نشاط آخر (report.exported)')
  })
})

describe("days and times in the tenant's timezone", () => {
  it.each([
    [RIYADH, '2026-12-20T20:59:59Z', '2026-12-20', '23:59'],
    [RIYADH, '2026-12-20T21:00:00Z', '2026-12-21', '00:00'],
    ['UTC', '2026-12-20T21:00:00Z', '2026-12-20', '21:00'],
    ['America/New_York', '2027-01-01T04:59:59Z', '2026-12-31', '23:59'],
    // An offset other than Z is the same moment.
    [RIYADH, '2026-12-21T00:30:00+05:00', '2026-12-20', '22:30'],
    // Berlin: 02:00 becomes 03:00 in March, and 03:00 becomes 02:00 in October.
    ['Europe/Berlin', '2026-03-29T00:59:59Z', '2026-03-29', '01:59'],
    ['Europe/Berlin', '2026-03-29T01:00:00Z', '2026-03-29', '03:00'],
    ['Europe/Berlin', '2026-10-25T00:30:00Z', '2026-10-25', '02:30'],
    ['Europe/Berlin', '2026-10-25T01:30:00Z', '2026-10-25', '02:30']
  ])('%s: %s is %s %s', (timezone, at, day, clock) => {
    expect([dayOf(at, timezone), clockOf(at, timezone)]).toEqual([day, clock])
  })

  it('does not round a time up', () => {
    expect(clockOf('2026-12-20T11:05:59.999Z', RIYADH)).toBe('14:05')
  })

  it('groups by day and keeps the order given', () => {
    const entry = (id: number, created_at: string) => ({ id, created_at })
    const entries = [
      entry(5, '2026-12-21T09:00:00Z'),
      entry(4, '2026-12-20T21:00:00Z'),
      entry(3, '2026-12-20T20:59:59Z'),
      entry(2, '2026-12-18T09:00:00Z'),
      entry(1, '2026-12-18T09:00:00Z')
    ] as Parameters<typeof groupByDay>[0]
    const ids = (timezone: string) =>
      groupByDay(entries, timezone).map((group) => [
        group.day,
        group.entries.map((one) => (one as { id: number }).id)
      ])
    expect(ids(RIYADH)).toEqual([
      ['2026-12-21', [5, 4]],
      ['2026-12-20', [3]],
      ['2026-12-18', [2, 1]]
    ])
    expect(ids('UTC')).toEqual([
      ['2026-12-21', [5]],
      ['2026-12-20', [4, 3]],
      ['2026-12-18', [2, 1]]
    ])
    expect(groupByDay([], RIYADH)).toEqual([])
  })
})

describe('the filter in the address', () => {
  it('reads a kind and a period', () => {
    const search = { action: 'membership.removed', from: '2026-12-01', to: '2026-12-30' }
    expect(read(search)).toEqual({ ...search, problem: null })
    expect(read({})).toEqual(NOTHING)
    expect(read({ from: '2028-02-29' })).toEqual({ ...NOTHING, from: '2028-02-29' })
  })

  it.each([
    '',
    'x',
    '2026-02-30',
    '2027-02-29',
    '2026-13-01',
    '2026-00-10',
    '2026-1-1',
    '20261201',
    '01/12/2026',
    ' 2026-12-01',
    '2026-12-01T00:00:00Z',
    '٢٠٢٦-١٢-٠١'
  ])('drops the day "%s"', (day) => {
    expect(read({ from: day, to: day })).toEqual(NOTHING)
  })

  it('drops an action that is not offered', () => {
    const others = ['', 'x', 'report.exported', 'MEMBERSHIP.REMOVED', 'constructor']
    for (const action of [...others, ...Object.keys(OPERATOR)]) {
      expect(read({ action }), action).toEqual(NOTHING)
    }
  })

  it('drops a repeated parameter and keeps the others', () => {
    const twice = ['2026-12-01', '2026-12-02']
    const to = '2026-12-30'
    expect(read({ from: twice, to })).toEqual({ ...NOTHING, to })
    expect(read({ action: ['membership.removed', 'region.created'], to })).toEqual({
      ...NOTHING,
      to
    })
  })

  it('finds a period the wrong way round, and keeps what was typed', () => {
    const wrong = { from: '2026-12-30', to: '2026-12-01' }
    expect(read(wrong)).toEqual({ ...NOTHING, ...wrong, problem: 'period' })
    const day = { from: '2026-12-30', to: '2026-12-30' }
    expect(read(day)).toEqual({ ...NOTHING, ...day })
    // A dropped day leaves no period to be wrong.
    expect(read({ from: '2026-12-30', to: '2026-02-30' }).problem).toBeNull()
  })
})

describe('the filter as the API gets it', () => {
  // Cairo's clocks change at midnight: on 24 April the day starts at 01:00.
  it.each([
    [RIYADH, '2026-12-21', '2026-12-20T21:00:00Z', '2026-12-21T21:00:00Z'],
    ['UTC', '2026-12-31', '2026-12-31T00:00:00Z', '2027-01-01T00:00:00Z'],
    ['America/New_York', '2026-12-21', '2026-12-21T05:00:00Z', '2026-12-22T05:00:00Z'],
    ['Europe/Berlin', '2026-03-29', '2026-03-28T23:00:00Z', '2026-03-29T22:00:00Z'],
    ['Europe/Berlin', '2026-10-25', '2026-10-24T22:00:00Z', '2026-10-25T23:00:00Z'],
    ['Africa/Cairo', '2026-04-23', '2026-04-22T22:00:00Z', '2026-04-23T22:00:00Z'],
    ['Africa/Cairo', '2026-04-24', '2026-04-23T22:00:00Z', '2026-04-24T21:00:00Z'],
    ['Africa/Cairo', '2026-10-29', '2026-10-28T21:00:00Z', '2026-10-29T22:00:00Z']
  ])('%s: all of %s and nothing else', (timezone, day, start, end) => {
    const query = toQuery(filter({ from: day, to: day }), timezone)
    for (const at of [query.from, query.to]) expect(at).toMatch(/T.*(Z|[+-]\d\d:\d\d)$/)
    expect([query.from, query.to].map((at) => Date.parse(at!))).toEqual(
      [start, end].map((at) => Date.parse(at))
    )
  })

  it('leaves out what is not set', () => {
    expect(toQuery(filter({}), RIYADH)).toStrictEqual({})
    const action = 'membership.removed'
    expect(toQuery(filter({ action }), RIYADH)).toStrictEqual({ action })
    expect(Object.keys(toQuery(filter({ to: '2026-12-21' }), RIYADH))).toEqual(['to'])
    expect(Object.keys(toQuery(filter({ from: '2026-12-21' }), RIYADH))).toEqual(['from'])
  })
})

describe('links', () => {
  const full = filter({ action: 'membership.removed', from: '2026-12-01', to: '2026-12-30' })
  const parts = (href: string) => {
    const url = new URL(href, 'http://localhost')
    return [url.pathname, Object.fromEntries(url.searchParams)]
  }

  it('have no locale, and only what is set', () => {
    expect(auditHref(filter({}))).toBe('/app/admin/audit')
    expect(auditHref(filter({}), 1)).toBe('/app/admin/audit')
    expect(auditHref(filter({}), 2)).toBe('/app/admin/audit?pages=2')
    expect(downloadHref(filter({}))).toBe('/app/admin/audit/download')
    const { action, from, to } = full
    expect(parts(auditHref(full, 3))).toEqual([
      '/app/admin/audit',
      { action, from, to, pages: '3' }
    ])
    expect(parts(downloadHref(full))).toEqual(['/app/admin/audit/download', { action, from, to }])
  })

  it('lead back to the same filter', () => {
    const search = Object.fromEntries(new URL(auditHref(full), 'http://localhost').searchParams)
    expect(read(search)).toEqual(full)
  })
})

describe('the person of an entry', () => {
  const ACTOR = 'a3f91c02-0000-4000-8000-000000000001'
  const person = (more: object) =>
    personOf({
      id: 1,
      created_at: '2026-12-20T09:00:00Z',
      actor_id: ACTOR,
      actor_type: 'user',
      action: 'region.created',
      entity_type: 'region',
      entity_id: null,
      metadata: {},
      actor_name: null,
      actor_erased: false,
      ...more
    } as Parameters<typeof personOf>[0])
  const nobody = { actor_id: null, actor_type: 'system' }

  it('is named, also after they left', () => {
    expect(person({ actor_name: 'نورة الحربي' })).toEqual({ kind: 'named', name: 'نورة الحربي' })
  })

  it('stays apart from another erased person', () => {
    const erased = { actor_erased: true }
    expect(person(erased)).toEqual({ kind: 'erased', code: 'a3f91c02' })
    expect(person({ ...erased, actor_id: '07be44d1-0000-4000-8000-000000000001' })).toEqual({
      kind: 'erased',
      code: '07be44d1'
    })
  })

  it('is the invited person only where nobody was signed in', () => {
    for (const action of ['invitation.account_requested', 'invitation.account_created']) {
      expect(person({ ...nobody, action }), action).toEqual({ kind: 'invited' })
      expect(person({ action, actor_name: 'Omar' }), action).toEqual({
        kind: 'named',
        name: 'Omar'
      })
    }
  })

  it('is LCCS for any other entry without a person', () => {
    for (const action of ['review.auto_approved', 'invitation.created', 'report.exported']) {
      expect(person({ ...nobody, action }), action).toEqual({ kind: 'automatic' })
    }
  })

  it('is unknown without a name or the erased mark', () => {
    expect(person({})).toEqual({ kind: 'unknown' })
  })
})

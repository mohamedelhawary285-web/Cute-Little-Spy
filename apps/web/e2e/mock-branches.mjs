/**
 * Branches and pictures for the mock API (spec 015 US13), and the two public
 * things a page loads by address: picture files and the street map file.
 *
 * Tenants and modes work as in mock-records.mjs. `Beta` has four branches on
 * the map, one without a location and one not approved; `Acme` is ours.
 */

import { randomUUID } from 'node:crypto'
import { readFileSync } from 'node:fs'

const OWN = '11111111-1111-1111-1111-111111111111'
const BETA = '22222222-2222-2222-2222-222222222222'
const RIYADH = 'dddddddd-0000-4000-8000-000000000001'
const HOST = 'http://127.0.0.1:4010'
const branch = (n) => `bbbbbbbb-0000-4000-8000-00000000000${n}`
const BEANS = 'aaaaaaaa-0000-4000-8000-000000000001'

/** © OpenStreetMap contributors, ODbL: a cut of central Riyadh. */
const MAP = readFileSync(new URL('./fixtures/riyadh.pmtiles', import.meta.url))
const files = new Map()

function seed(empty) {
  const locations = [
    [1, BETA, 'Olaya', 'Olaya Street, Riyadh', 24.6955, 46.6805, 'approved'],
    [2, BETA, 'Tahlia', null, 24.7005, 46.6865, 'approved'],
    [3, BETA, 'Al Malqa', null, 24.7025, 46.6725, 'approved'],
    [4, BETA, 'Al Rawdah', null, null, null, 'approved'],
    [5, BETA, 'Diriyah', null, 24.6925, 46.6735, 'submitted'],
    [6, OWN, 'Kingdom Centre', null, 24.697, 46.6835, 'approved'],
    [7, OWN, 'King Fahd Road', null, 24.7, 46.675, 'approved']
  ].map(([n, company_id, name, address, lat, long, review_state]) => ({
    id: branch(n),
    company_id,
    name,
    address,
    lat,
    long,
    region_id: RIYADH,
    country: 'SA',
    review_state
  }))
  const pictures = [
    [branch(1), null, 'Storefront', '2026-11-22', 'approved'],
    [branch(1), null, 'Coffee shelf', '2026-11-20', 'approved'],
    [branch(1), null, 'Price board', '2026-11-18', 'approved'],
    [branch(1), null, 'Window poster', '2026-11-02', 'submitted'],
    [branch(2), null, 'Entrance', '2026-10-30', 'approved'],
    [null, BEANS, 'Bag of beans', '2026-10-01', 'approved']
  ].map(([location_id, product_id, alt_text, taken_on, review_state]) =>
    picture({ location_id, product_id, alt_text, taken_on, review_state })
  )
  return empty
    ? { locations: [], pictures: [], regions: [] }
    : {
        locations,
        pictures,
        regions: [{ id: RIYADH, name_en: 'Riyadh', name_ar: 'الرياض', country: 'SA' }]
      }
}

function picture(fields) {
  const id = randomUUID()
  return {
    id,
    url: null,
    src: `${HOST}/pictures/${id}`,
    created_at: '2026-12-01T10:00:00Z',
    ...fields
  }
}

const tenants = new Map()
function stateOf(tenant) {
  if (!tenants.has(tenant)) tenants.set(tenant, seed(tenant.startsWith('empty-')))
  return tenants.get(tenant)
}

/** A plain drawing in the page's own grey, or the uploaded file. */
const DRAWING =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 3"><path fill="#5C505D" d="M0 0h4v3H0z"/><path fill="#D8CBCB" d="M1 1h2v1H1z"/></svg>'

export function servePublic(req, res, url) {
  if (url.pathname.startsWith('/pictures/')) {
    const file = files.get(url.pathname)
    res.writeHead(200, { 'content-type': file ? 'image/png' : 'image/svg+xml' })
    res.end(file ?? DRAWING)
    return true
  }
  if (url.pathname !== '/riyadh.pmtiles') return false
  const [from, to] = (/bytes=(\d+)-(\d+)/.exec(req.headers.range ?? '')?.slice(1) ?? [0, 0]).map(
    Number
  )
  const part = MAP.subarray(from, to + 1)
  res.writeHead(206, {
    'access-control-allow-origin': '*',
    'access-control-expose-headers': 'etag,content-range',
    'content-range': `bytes ${from}-${from + part.length - 1}/${MAP.length}`,
    'content-length': part.length,
    etag: '"riyadh"'
  })
  res.end(part)
  return true
}

function metres(a, b) {
  const rad = Math.PI / 180
  const x = (b.long - a.long) * rad * Math.cos(((a.lat + b.lat) / 2) * rad)
  return Math.hypot(x, (b.lat - a.lat) * rad) * 6_371_000
}

function branches(state, companyId, editor) {
  const approved = (l) => l.review_state === 'approved'
  const own = state.locations.filter((l) => l.company_id === OWN && approved(l) && l.lat !== null)
  const items = state.locations
    .filter((l) => l.company_id === companyId && (editor || approved(l)))
    .map((l) => {
      const shown = state.pictures.filter((p) => p.location_id === l.id && approved(p))
      const near =
        companyId === OWN || l.lat === null || !approved(l)
          ? undefined
          : own
              .map((o) => ({ branch_id: o.id, name: o.name, metres: metres(l, o) }))
              .sort((a, b) => a.metres - b.metres)[0]
      return {
        id: l.id,
        name: l.name,
        address: l.address,
        lat: l.lat,
        lng: l.long,
        review_state: l.review_state,
        nearest: near ?? null,
        pictures: shown.length,
        latest_picture_on:
          shown
            .map((p) => p.taken_on)
            .filter(Boolean)
            .sort()
            .at(-1) ?? null
      }
    })
    .sort((a, b) => (a.nearest?.metres ?? Infinity) - (b.nearest?.metres ?? Infinity))
  return {
    items,
    own: own.map((o) => ({ id: o.id, name: o.name, lat: o.lat, lng: o.long })),
    unplaced: items.filter((i) => i.lat === null).length
  }
}

const page = (items) => ({ items, next_cursor: null, total: items.length })
const PNG = [0x89, 0x50, 0x4e, 0x47]

/** Like `answerRecords`: `[status, body or slug]`, or null when not ours. */
export async function answerBranches(method, url, tenant, body) {
  const mode = tenant.split('-')[0]
  const editor = mode !== 'viewer'
  const state = stateOf(tenant)
  const get = (name) => url.searchParams.get(name)
  const [, kind, id, tail] = url.pathname.split('/')

  if (kind === 'branches') {
    if (mode === 'broken') return [500, 'internal_error']
    if (mode === 'forbidden') return [403, 'forbidden']
    return [200, branches(state, get('company_id'), editor)]
  }
  if (kind === 'reviews' && (id === 'locations' || id === 'store-images')) {
    const list = id === 'locations' ? state.locations : state.pictures
    const record = list.find((r) => r.id === tail)
    if (!record) return [404, 'not_found']
    if (mode === 'unsent') return [500, 'internal_error']
    record.review_state = body.to_state
    return [200, record]
  }
  if (!['regions', 'locations', 'store-images'].includes(kind)) return null
  if (method !== 'GET' && !editor) return [403, 'forbidden']

  if (kind === 'regions') {
    if (method === 'GET') return [200, page(state.regions)]
    const region = { ...body, id: randomUUID() }
    state.regions.push(region)
    return [201, region]
  }
  if (kind === 'store-images' && id === 'upload') {
    const file = body.get('file')
    if (file.size > 10 * 1024 * 1024) return [413, 'picture_too_large']
    const bytes = Buffer.from(await file.arrayBuffer())
    if (!PNG.every((b, i) => bytes[i] === b)) return [415, 'picture_type_unsupported']
    const made = picture({
      location_id: body.get('location_id'),
      product_id: body.get('product_id'),
      alt_text: body.get('alt_text'),
      taken_on: body.get('taken_on') || null,
      review_state: 'draft'
    })
    files.set(new URL(made.src).pathname, bytes)
    state.pictures.push(made)
    return [201, made]
  }

  const list = kind === 'locations' ? state.locations : state.pictures
  if (!id && method === 'POST') {
    const record = { ...body, id: randomUUID(), review_state: 'draft' }
    list.push(record)
    return [201, record]
  }
  if (!id) {
    const of = (p) =>
      (!get('location_id') || p.location_id === get('location_id')) &&
      (!get('product_id') || p.product_id === get('product_id')) &&
      (!get('company_id') || kind === 'store-images' || p.company_id === get('company_id'))
    return [200, page(list.filter((r) => of(r) && (editor || r.review_state === 'approved')))]
  }
  const record = list.find((r) => r.id === id)
  if (!record) return [404, 'not_found']
  if (method === 'PATCH') {
    delete body.reason
    return [200, Object.assign(record, body, { review_state: 'draft' })]
  }
  if (method === 'DELETE') {
    const reviewed = (p) => p.location_id === id && p.review_state !== 'draft'
    if (kind === 'locations' && state.pictures.some(reviewed)) return [403, 'forbidden']
    list.splice(list.indexOf(record), 1)
    return [204, null]
  }
  return [200, record]
}

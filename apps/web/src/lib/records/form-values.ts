import { readAmount, readWebsite } from './input'
import {
  MECHANICS,
  SOURCE_KINDS,
  UUID,
  type Mechanic,
  type SaveState,
  type SourceKind
} from './types'

/**
 * What each form of a company's pages holds (spec 015 T101, T112, T039),
 * checked and in the shape the API takes. Every value comes from the browser,
 * so ids are checked before they reach an address.
 */

export type Refusal = Extract<SaveState, { status: 'error' }>

/** The record to change, or the one a new record belongs to. */
type Target = { id: string; reason: string | null } | { parent: string }
type Read<T> = Refusal | { target: Target; body: T }

export const refused = (fields: Record<string, string>, code: string | null = null): Refusal => ({
  status: 'error',
  fields,
  code
})

export const text = (form: FormData, name: string) => String(form.get(name) ?? '').trim()
const textOrNull = (form: FormData, name: string) => text(form, name) || null
export const reasonOf = (form: FormData) => textOrNull(form, 'reason')

const DAY = /^\d{4}-\d{2}-\d{2}$/
const CURRENCY = /^[A-Z]{3}$/

/** The body with its target, unless a field or an id is wrong. */
function checked<T>(
  form: FormData,
  parentName: 'company_id' | 'product_id',
  fields: Record<string, string>,
  body: T
): Read<T> {
  if (Object.keys(fields).length) return refused(fields)
  const id = text(form, 'id')
  const parent = text(form, parentName)
  if (!UUID.test(id || parent)) return refused({}, 'failed')
  return { target: id ? { id, reason: reasonOf(form) } : { parent }, body }
}

export function readCompetitor(form: FormData) {
  const name = text(form, 'name')
  const country = text(form, 'country')
  const typed = text(form, 'website')
  // The API takes any text here, so what is not an address is refused by us.
  const website = typed ? readWebsite(typed) : null
  const fields: Record<string, string> = {}
  if (!name) fields.name = 'required'
  if (typed && !website) fields.website = 'invalid'
  if (Object.keys(fields).length) return refused(fields)
  const body = { name, country: /^[A-Z]{2}$/.test(country) ? country : null, website }
  return { body: { kind: 'competitor' as const, ...body } }
}

export function readPrice(form: FormData) {
  const amount = readAmount(text(form, 'amount'))
  const currency = text(form, 'currency')
  const since = text(form, 'effective_from')
  const kind = text(form, 'source_kind') as SourceKind

  const fields: Record<string, string> = {}
  if (!CURRENCY.test(currency)) fields.currency = 'invalid'
  if (!DAY.test(since)) fields.effective_from = 'invalid'
  if (amount === null) return refused({ ...fields, amount: 'invalid' })
  return checked(form, 'product_id', fields, {
    amount,
    currency,
    effective_from: since,
    source_kind: SOURCE_KINDS.includes(kind) ? kind : null,
    source_locator: textOrNull(form, 'source_locator')
  })
}

export function readProduct(form: FormData) {
  const name = text(form, 'name')
  const sku = text(form, 'sku')
  const fields: Record<string, string> = {}
  if (!name) fields.name = 'required'
  if (!sku) fields.sku = 'required'
  return checked(form, 'company_id', fields, { name, sku, category: textOrNull(form, 'category') })
}

/** A coordinate as the form sends it: a plain number in range, or null. */
function coordinate(form: FormData, name: string, limit: number): number | null {
  const typed = text(form, name)
  const value = Number(typed)
  return typed && Number.isFinite(value) && Math.abs(value) <= limit ? value : null
}

/** A branch without its region, which only the API's list can confirm. */
export function readBranch(form: FormData) {
  const name = text(form, 'name')
  const region = {
    id: text(form, 'region_id'),
    // Only sent while the customer has no regions at all.
    newName: text(form, 'region_name')
  }
  const fields: Record<string, string> = {}
  if (!name) fields.name = 'required'
  if (!UUID.test(region.id) && !region.newName) fields.region_id = 'required'
  const lat = coordinate(form, 'lat', 90)
  const long = coordinate(form, 'lng', 180)
  const placed = lat !== null && long !== null
  const read = checked(form, 'company_id', fields, {
    name,
    address: textOrNull(form, 'address'),
    lat: placed ? lat : null,
    long: placed ? long : null
  })
  return 'status' in read ? read : { ...read, region }
}

export function readPicture(form: FormData) {
  const id = text(form, 'id')
  const altText = text(form, 'alt_text')
  if (!altText) return refused({ alt_text: 'required' })
  if (!UUID.test(id)) return refused({}, 'failed')
  const takenOn = textOrNull(form, 'taken_on')
  return { id, body: { alt_text: altText, taken_on: takenOn, reason: reasonOf(form) } }
}

/** The two days of a campaign or offer; what is wrong with them goes in `fields`. */
function readDates(form: FormData, fields: Record<string, string>) {
  const starts_on = text(form, 'starts_on')
  const ends_on = textOrNull(form, 'ends_on')
  if (!DAY.test(starts_on)) fields.starts_on = 'required'
  if (ends_on && !DAY.test(ends_on)) fields.ends_on = 'invalid'
  else if (ends_on && ends_on < starts_on) fields.ends_on = 'before'
  return { starts_on, ends_on }
}

export function readCampaign(form: FormData) {
  const name = text(form, 'name')
  const channel = text(form, 'channel')
  const spent = text(form, 'spend_estimate')
  const spend = spent ? readAmount(spent) : null
  const currency = text(form, 'currency')

  const fields: Record<string, string> = {}
  if (!name) fields.name = 'required'
  if (!channel) fields.channel = 'required'
  const dates = readDates(form, fields)
  if (spent && spend === null) fields.spend_estimate = 'invalid'
  if (spend !== null && !CURRENCY.test(currency)) fields.currency = 'invalid'
  return checked(form, 'company_id', fields, {
    name,
    channel,
    objective: textOrNull(form, 'objective'),
    description: textOrNull(form, 'description'),
    ...dates,
    spend_estimate: spend,
    currency: spend === null ? null : currency
  })
}

/** What an offer takes off: nothing, a percentage or an amount of money. */
function readValue(form: FormData, fields: Record<string, string>) {
  const kind = text(form, 'value_kind') as 'percent' | 'amount' | ''
  if (kind !== 'percent' && kind !== 'amount') {
    return { value: null, value_kind: null, currency: null }
  }
  const value = readAmount(text(form, 'value'))
  const currency = text(form, 'currency')
  if (value === null || Number(value) === 0) fields.value = 'invalid'
  if (kind === 'percent' && Number(value) > 100) fields.value = 'percent'
  if (kind === 'amount' && !CURRENCY.test(currency)) fields.currency = 'invalid'
  return { value, value_kind: kind, currency: kind === 'amount' ? currency : null }
}

export function readOffer(form: FormData) {
  const title = text(form, 'title')
  const mechanic = text(form, 'mechanic') as Mechanic
  // One list holds both, because an offer has a region or a branch, never both.
  const [area, areaId = ''] = text(form, 'area').split(':')

  const fields: Record<string, string> = {}
  if (!title) fields.title = 'required'
  if (!MECHANICS.includes(mechanic)) fields.mechanic = 'required'
  const value = readValue(form, fields)
  const dates = readDates(form, fields)
  const campaignId = text(form, 'campaign_id')
  const productId = text(form, 'product_id')
  const read = checked(form, 'company_id', fields, {
    title,
    mechanic,
    campaign_id: campaignId || null,
    product_id: productId || null,
    region_id: area === 'region' ? areaId : null,
    location_id: area === 'branch' ? areaId : null,
    ...value,
    ...dates
  })
  if ('status' in read) return read
  const named = [campaignId, productId, areaId]
  return named.some((id) => id && !UUID.test(id)) ? refused({}, 'failed') : read
}

'use server'

import { refresh } from 'next/cache'
import { getLocale } from 'next-intl/server'

import { redirect } from '@/i18n/navigation'
import { ApiError } from '@/lib/api/errors'

import { readAmount, readWebsite } from './input'
import { sendForReview, type Dimension, type Saved } from './review'
import { getApi, getRegions, getTenant } from './server'
import {
  companyHref,
  MECHANICS,
  SOURCE_KINDS,
  UUID,
  type Mechanic,
  type SaveState,
  type SourceKind
} from './types'

/**
 * The writes of a company's pages (spec 015 T101, T112, T039).
 *
 * The API decides who may do what and records it; these functions read a form,
 * call it as the signed-in user and turn its answer into something the form
 * can show. Every argument comes from the browser, so ids are checked before
 * they reach an address.
 */

type Api = NonNullable<Awaited<ReturnType<typeof getApi>>>

const text = (form: FormData, name: string) => String(form.get(name) ?? '').trim()
const refused = (fields: Record<string, string>, code: string | null = null): SaveState => ({
  status: 'error',
  fields,
  code
})

function explain(cause: unknown): SaveState {
  if (!(cause instanceof ApiError)) {
    // No answer came back, so the record may exist. Never "try again".
    return refused({}, 'unknown')
  }
  switch (cause.slug) {
    case 'duplicate_sku':
      return refused({ sku: 'taken' })
    case 'date_range_invalid':
      return refused({ ends_on: 'before' })
    // What the form named was moved or removed after the page was loaded.
    case 'company_mismatch':
    case 'cross_tenant_reference':
    case 'invalid_transition':
    case 'not_found':
      return refused({}, 'changed')
    case 'forbidden':
      return refused({}, 'forbidden')
    case 'validation_failed': {
      const errors = Array.isArray(cause.problem.errors) ? cause.problem.errors : []
      const fields: Record<string, string> = {}
      for (const error of errors as Array<{ field?: unknown; code?: unknown }>) {
        if (typeof error?.field === 'string' && error.field) {
          fields[error.field] = error.code === 'required' ? 'required' : 'invalid'
        }
      }
      return refused(fields, Object.keys(fields).length ? null : 'failed')
    }
    default:
      return refused({}, cause.problem.status >= 500 ? 'unknown' : 'failed')
  }
}

async function send(api: Api, dimension: Dimension, record: Saved): Promise<SaveState> {
  const sent = await sendForReview(api.client, dimension, record)
  refresh()
  return { status: 'saved', sent, id: record.id }
}

/** Adds a competitor and sends it for review. It joins the lists once approved. */
export async function saveCompetitor(form: FormData): Promise<SaveState> {
  const name = text(form, 'name')
  const country = text(form, 'country')
  const typed = text(form, 'website')
  // The API takes any text here, so what is not an address is refused by us.
  const website = typed ? readWebsite(typed) : null
  const fields: Record<string, string> = {}
  if (!name) fields.name = 'required'
  if (typed && !website) fields.website = 'invalid'
  if (Object.keys(fields).length) return refused(fields)

  const api = await getApi()
  if (!api) return refused({}, 'signedOut')
  let saved
  try {
    saved = await api.client.call('create_company_companies_post', {
      body: {
        kind: 'competitor',
        name,
        country: /^[A-Z]{2}$/.test(country) ? country : null,
        website
      }
    })
  } catch (cause) {
    return explain(cause)
  }
  return send(api, 'companies', saved)
}

export async function savePrice(form: FormData): Promise<SaveState> {
  const id = text(form, 'id')
  const productId = text(form, 'product_id')
  const amount = readAmount(text(form, 'amount'))
  const currency = text(form, 'currency')
  const since = text(form, 'effective_from')
  const kind = text(form, 'source_kind')

  const fields: Record<string, string> = {}
  if (amount === null) fields.amount = 'invalid'
  if (!/^[A-Z]{3}$/.test(currency)) fields.currency = 'invalid'
  if (!/^\d{4}-\d{2}-\d{2}$/.test(since)) fields.effective_from = 'invalid'
  if (amount === null || Object.keys(fields).length) return refused(fields)
  if (id ? !UUID.test(id) : !UUID.test(productId)) return refused({}, 'failed')

  const api = await getApi()
  if (!api) return refused({}, 'signedOut')
  const body = {
    amount,
    currency,
    effective_from: since,
    source_kind: SOURCE_KINDS.includes(kind as SourceKind) ? (kind as SourceKind) : null,
    source_locator: text(form, 'source_locator') || null
  }
  let saved
  try {
    saved = id
      ? await api.client.call('update_price_prices__price_id__patch', {
          pathParams: { price_id: id },
          body: { ...body, reason: text(form, 'reason') || null }
        })
      : await api.client.call('create_price_prices_post', {
          body: { ...body, product_id: productId }
        })
  } catch (cause) {
    return explain(cause)
  }
  return send(api, 'prices', saved)
}

export async function saveProduct(form: FormData): Promise<SaveState> {
  const id = text(form, 'id')
  const companyId = text(form, 'company_id')
  const name = text(form, 'name')
  const sku = text(form, 'sku')

  const fields: Record<string, string> = {}
  if (!name) fields.name = 'required'
  if (!sku) fields.sku = 'required'
  if (Object.keys(fields).length) return refused(fields)
  if (id ? !UUID.test(id) : !UUID.test(companyId)) return refused({}, 'failed')

  const api = await getApi()
  if (!api) return refused({}, 'signedOut')
  const body = { name, sku, category: text(form, 'category') || null }
  let saved
  try {
    saved = id
      ? await api.client.call('update_product_products__id__patch', {
          pathParams: { id },
          body: { ...body, reason: text(form, 'reason') || null }
        })
      : await api.client.call('create_product_products_post', {
          body: { ...body, company_id: companyId }
        })
  } catch (cause) {
    return explain(cause)
  }
  return send(api, 'products', saved)
}

/** A coordinate as the form sends it: a plain number in range, or null. */
function coordinate(form: FormData, name: string, limit: number): number | null {
  const typed = text(form, name)
  const value = Number(typed)
  return typed && Number.isFinite(value) && Math.abs(value) <= limit ? value : null
}

export async function saveBranch(form: FormData): Promise<SaveState> {
  const id = text(form, 'id')
  const companyId = text(form, 'company_id')
  const name = text(form, 'name')
  const regionId = text(form, 'region_id')
  // Only sent while the customer has no regions at all.
  const newRegion = text(form, 'region_name')

  const fields: Record<string, string> = {}
  if (!name) fields.name = 'required'
  if (!UUID.test(regionId) && !newRegion) fields.region_id = 'required'
  if (Object.keys(fields).length) return refused(fields)
  if (id ? !UUID.test(id) : !UUID.test(companyId)) return refused({}, 'failed')

  const api = await getApi()
  if (!api) return refused({}, 'signedOut')
  const locale = await getLocale()
  const regions = await getRegions(locale)
  if (!regions) return refused({}, 'failed')
  let region = regions.find((r) => (newRegion ? r.name === newRegion : r.id === regionId))
  const lat = coordinate(form, 'lat', 90)
  const lng = coordinate(form, 'lng', 180)
  const placed = lat !== null && lng !== null
  let saved
  try {
    if (!region) {
      if (!newRegion) return refused({ region_id: 'invalid' })
      const made = await api.client.call('create_region_regions_post', {
        body: { country: (await getTenant()).country, name_en: newRegion, name_ar: newRegion }
      })
      region = { id: made.id, name: newRegion, country: made.country }
    }
    const body = {
      name,
      address: text(form, 'address') || null,
      region_id: region.id,
      country: region.country,
      lat: placed ? lat : null,
      long: placed ? lng : null
    }
    saved = id
      ? await api.client.call('update_location_locations__location_id__patch', {
          pathParams: { location_id: id },
          body: { ...body, reason: text(form, 'reason') || null }
        })
      : await api.client.call('create_location_locations_post', {
          body: { ...body, company_id: companyId }
        })
  } catch (cause) {
    return explain(cause)
  }
  return send(api, 'locations', saved)
}

/** Changes what a picture says. The file itself never changes. */
export async function savePicture(form: FormData): Promise<SaveState> {
  const id = text(form, 'id')
  const altText = text(form, 'alt_text')
  const takenOn = text(form, 'taken_on')
  if (!altText) return refused({ alt_text: 'required' })
  if (!UUID.test(id)) return refused({}, 'failed')
  const api = await getApi()
  if (!api) return refused({}, 'signedOut')
  let saved
  try {
    saved = await api.client.call('update_store_image_store_images__id__patch', {
      pathParams: { id },
      body: {
        alt_text: altText,
        taken_on: takenOn || null,
        reason: text(form, 'reason') || null
      }
    })
  } catch (cause) {
    return explain(cause)
  }
  return send(api, 'store-images', saved)
}

const DAY = /^\d{4}-\d{2}-\d{2}$/

/** The two days of a campaign or offer, and what is wrong with them. */
function readDates(form: FormData, fields: Record<string, string>) {
  const starts_on = text(form, 'starts_on')
  const ends_on = text(form, 'ends_on') || null
  if (!DAY.test(starts_on)) fields.starts_on = 'required'
  if (ends_on && !DAY.test(ends_on)) fields.ends_on = 'invalid'
  else if (ends_on && ends_on < starts_on) fields.ends_on = 'before'
  return { starts_on, ends_on }
}

export async function saveCampaign(form: FormData): Promise<SaveState> {
  const id = text(form, 'id')
  const companyId = text(form, 'company_id')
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
  if (spend !== null && !/^[A-Z]{3}$/.test(currency)) fields.currency = 'invalid'
  if (Object.keys(fields).length) return refused(fields)
  if (id ? !UUID.test(id) : !UUID.test(companyId)) return refused({}, 'failed')

  const api = await getApi()
  if (!api) return refused({}, 'signedOut')
  const body = {
    name,
    channel,
    objective: text(form, 'objective') || null,
    description: text(form, 'description') || null,
    ...dates,
    spend_estimate: spend,
    currency: spend === null ? null : currency
  }
  let saved
  try {
    saved = id
      ? await api.client.call('update_campaign_campaigns__id__patch', {
          pathParams: { id },
          body: { ...body, reason: text(form, 'reason') || null }
        })
      : await api.client.call('create_campaign_campaigns_post', {
          body: { ...body, company_id: companyId }
        })
  } catch (cause) {
    return explain(cause)
  }
  return send(api, 'campaigns', saved)
}

export async function saveOffer(form: FormData): Promise<SaveState> {
  const id = text(form, 'id')
  const companyId = text(form, 'company_id')
  const title = text(form, 'title')
  const mechanic = text(form, 'mechanic')
  const asked = text(form, 'value_kind')
  const kind: 'percent' | 'amount' | null = asked === 'percent' || asked === 'amount' ? asked : null
  const value = kind ? readAmount(text(form, 'value')) : null
  const currency = text(form, 'currency')
  // One list holds both, because an offer has a region or a branch, never both.
  const [area, areaId = ''] = text(form, 'area').split(':')

  const fields: Record<string, string> = {}
  if (!title) fields.title = 'required'
  if (!MECHANICS.includes(mechanic as Mechanic)) fields.mechanic = 'required'
  if (kind && (value === null || Number(value) === 0)) fields.value = 'invalid'
  if (kind === 'percent' && Number(value) > 100) fields.value = 'percent'
  if (kind === 'amount' && !/^[A-Z]{3}$/.test(currency)) fields.currency = 'invalid'
  const dates = readDates(form, fields)
  if (Object.keys(fields).length) return refused(fields)
  const named = [text(form, 'campaign_id'), text(form, 'product_id'), areaId]
  if (named.some((n) => n && !UUID.test(n))) return refused({}, 'failed')
  if (id ? !UUID.test(id) : !UUID.test(companyId)) return refused({}, 'failed')

  const api = await getApi()
  if (!api) return refused({}, 'signedOut')
  const body = {
    title,
    mechanic: mechanic as Mechanic,
    campaign_id: named[0] || null,
    product_id: named[1] || null,
    region_id: area === 'region' ? areaId : null,
    location_id: area === 'branch' ? areaId : null,
    value,
    value_kind: kind,
    currency: kind === 'amount' ? currency : null,
    ...dates
  }
  let saved
  try {
    saved = id
      ? await api.client.call('update_promotion_promotions__id__patch', {
          pathParams: { id },
          body: { ...body, reason: text(form, 'reason') || null }
        })
      : await api.client.call('create_promotion_promotions_post', {
          body: { ...body, company_id: companyId }
        })
  } catch (cause) {
    return explain(cause)
  }
  return send(api, 'promotions', saved)
}

export async function removeRecord(form: FormData): Promise<SaveState> {
  const id = text(form, 'id')
  const kind = text(form, 'kind')
  if (!UUID.test(id)) return refused({}, 'failed')
  const api = await getApi()
  if (!api) return refused({}, 'signedOut')
  const body = { reason: text(form, 'reason') || null }
  try {
    if (kind === 'product') {
      await api.client.call('delete_product_products__id__delete', { pathParams: { id }, body })
    } else if (kind === 'branch') {
      await api.client.call('delete_location_locations__location_id__delete', {
        pathParams: { location_id: id },
        body
      })
    } else if (kind === 'picture') {
      await api.client.call('delete_store_image_store_images__id__delete', {
        pathParams: { id },
        body
      })
    } else if (kind === 'campaign') {
      await api.client.call('delete_campaign_campaigns__id__delete', { pathParams: { id }, body })
    } else if (kind === 'offer') {
      await api.client.call('delete_promotion_promotions__id__delete', { pathParams: { id }, body })
    } else {
      await api.client.call('delete_price_prices__price_id__delete', {
        pathParams: { price_id: id },
        body
      })
    }
  } catch (cause) {
    // An offer names it, and what an offer names stays (data-model §6).
    if (cause instanceof ApiError && cause.slug === 'conflict') {
      return refused({}, kind === 'campaign' ? 'campaignInUse' : 'offerNamesIt')
    }
    const answer = explain(cause)
    // What was reviewed stays, so the product or branch it belongs to does too.
    if (answer.status === 'error' && answer.code === 'forbidden') {
      if (kind === 'product') return refused({}, 'productInUse')
      if (kind === 'branch') return refused({}, 'branchInUse')
    }
    return answer
  }
  const companyId = text(form, 'company_id')
  if ((kind === 'product' || kind === 'branch') && UUID.test(companyId)) {
    const href = companyHref(companyId, kind === 'branch' ? 'branches' : 'products')
    redirect({ href, locale: await getLocale() })
  }
  refresh()
  return { status: 'saved', sent: true }
}

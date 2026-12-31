'use server'

import { refresh } from 'next/cache'
import { getLocale } from 'next-intl/server'

import { redirect } from '@/i18n/navigation'
import { apiForForm } from '@/lib/account/form-tenant'
import type { ApiClient } from '@/lib/api/client'
import { ApiError } from '@/lib/api/errors'

import {
  readBranch,
  readCampaign,
  readCompetitor,
  readOffer,
  readPicture,
  readPrice,
  readProduct,
  reasonOf,
  refused,
  text,
  type Refusal
} from './form-values'
import { sendForReview, type Dimension, type Saved } from './review'
import { getRegions, getTenant } from './server'
import { companyHref, UUID, type Region, type SaveState } from './types'
import { logCaught } from '@/lib/log'

/**
 * The writes of a company's pages (spec 015 T101, T112, T039).
 *
 * The API decides who may do what and records it; these functions read a form
 * (`form-values.ts`), call it as the signed-in user and turn its answer into
 * something the form can show.
 */

/** A refusal found while writing, thrown so that nothing after it runs. */
class Refused extends Error {
  constructor(readonly state: Refusal) {
    super('refused')
  }
}

function explain(cause: unknown): Refusal {
  if (cause instanceof Refused) return cause.state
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

/** Writes a record as the signed-in user, in the team its form was drawn for, then sends it for review. */
async function save(
  form: FormData,
  dimension: Dimension,
  write: (client: ApiClient) => Promise<Saved>
): Promise<SaveState> {
  const api = await apiForForm(form)
  if (typeof api === 'string') return refused({}, api)
  let record: Saved
  try {
    record = await write(api.client)
  } catch (cause) {
    if (!(cause instanceof Refused)) logCaught('records.save', cause)
    return explain(cause)
  }
  const sent = await sendForReview(api.client, dimension, record)
  refresh()
  return { status: 'saved', sent, id: record.id }
}

/** Adds a competitor and sends it for review. It joins the lists once approved. */
export async function saveCompetitor(form: FormData): Promise<SaveState> {
  const read = readCompetitor(form)
  if ('status' in read) return read
  return save(form, 'companies', (client) =>
    client.call('create_company_companies_post', { body: read.body })
  )
}

export async function savePrice(form: FormData): Promise<SaveState> {
  const read = readPrice(form)
  if ('status' in read) return read
  const { target, body } = read
  return save(form, 'prices', (client) =>
    'id' in target
      ? client.call('update_price_prices__price_id__patch', {
          pathParams: { price_id: target.id },
          body: { ...body, reason: target.reason }
        })
      : client.call('create_price_prices_post', { body: { ...body, product_id: target.parent } })
  )
}

export async function saveProduct(form: FormData): Promise<SaveState> {
  const read = readProduct(form)
  if ('status' in read) return read
  const { target, body } = read
  return save(form, 'products', (client) =>
    'id' in target
      ? client.call('update_product_products__id__patch', {
          pathParams: { id: target.id },
          body: { ...body, reason: target.reason }
        })
      : client.call('create_product_products_post', {
          body: { ...body, company_id: target.parent }
        })
  )
}

/** The region a branch names, made first when the customer has none. */
async function regionFor(
  client: ApiClient,
  asked: { id: string; newName: string }
): Promise<Region> {
  const regions = await getRegions(await getLocale())
  if (!regions) throw new Refused(refused({}, 'failed'))
  const known = regions.find((r) => (asked.newName ? r.name === asked.newName : r.id === asked.id))
  if (known) return known
  if (!asked.newName) throw new Refused(refused({ region_id: 'invalid' }))
  const made = await client.call('create_region_regions_post', {
    body: {
      country: (await getTenant()).country,
      name_en: asked.newName,
      name_ar: asked.newName
    }
  })
  return { id: made.id, name: asked.newName, country: made.country }
}

export async function saveBranch(form: FormData): Promise<SaveState> {
  const read = readBranch(form)
  if ('status' in read) return read
  const { target } = read
  return save(form, 'locations', async (client) => {
    const region = await regionFor(client, read.region)
    const body = { ...read.body, region_id: region.id, country: region.country }
    return 'id' in target
      ? client.call('update_location_locations__location_id__patch', {
          pathParams: { location_id: target.id },
          body: { ...body, reason: target.reason }
        })
      : client.call('create_location_locations_post', {
          body: { ...body, company_id: target.parent }
        })
  })
}

/** Changes what a picture says. The file itself never changes. */
export async function savePicture(form: FormData): Promise<SaveState> {
  const read = readPicture(form)
  if ('status' in read) return read
  return save(form, 'store-images', (client) =>
    client.call('update_store_image_store_images__id__patch', {
      pathParams: { id: read.id },
      body: read.body
    })
  )
}

export async function saveCampaign(form: FormData): Promise<SaveState> {
  const read = readCampaign(form)
  if ('status' in read) return read
  const { target, body } = read
  return save(form, 'campaigns', (client) =>
    'id' in target
      ? client.call('update_campaign_campaigns__id__patch', {
          pathParams: { id: target.id },
          body: { ...body, reason: target.reason }
        })
      : client.call('create_campaign_campaigns_post', {
          body: { ...body, company_id: target.parent }
        })
  )
}

export async function saveOffer(form: FormData): Promise<SaveState> {
  const read = readOffer(form)
  if ('status' in read) return read
  const { target, body } = read
  return save(form, 'promotions', (client) =>
    'id' in target
      ? client.call('update_promotion_promotions__id__patch', {
          pathParams: { id: target.id },
          body: { ...body, reason: target.reason }
        })
      : client.call('create_promotion_promotions_post', {
          body: { ...body, company_id: target.parent }
        })
  )
}

type Remove = (client: ApiClient, id: string, body: { reason: string | null }) => Promise<unknown>

const REMOVE = {
  price: (client, id, body) =>
    client.call('delete_price_prices__price_id__delete', { pathParams: { price_id: id }, body }),
  product: (client, id, body) =>
    client.call('delete_product_products__id__delete', { pathParams: { id }, body }),
  branch: (client, id, body) =>
    client.call('delete_location_locations__location_id__delete', {
      pathParams: { location_id: id },
      body
    }),
  picture: (client, id, body) =>
    client.call('delete_store_image_store_images__id__delete', { pathParams: { id }, body }),
  campaign: (client, id, body) =>
    client.call('delete_campaign_campaigns__id__delete', { pathParams: { id }, body }),
  offer: (client, id, body) =>
    client.call('delete_promotion_promotions__id__delete', { pathParams: { id }, body })
} satisfies Record<string, Remove>
type Removable = keyof typeof REMOVE

/** Why a record stays, where the kind of record says more than the problem. */
function explainRemoval(kind: Removable, cause: unknown): Refusal {
  // An offer names it, and what an offer names stays (data-model §6).
  if (cause instanceof ApiError && cause.slug === 'conflict') {
    return refused({}, kind === 'campaign' ? 'campaignInUse' : 'offerNamesIt')
  }
  const answer = explain(cause)
  // What was reviewed stays, so the product or branch it belongs to does too.
  if (answer.code === 'forbidden') {
    if (kind === 'product') return refused({}, 'productInUse')
    if (kind === 'branch') return refused({}, 'branchInUse')
  }
  return answer
}

export async function removeRecord(form: FormData): Promise<SaveState> {
  const id = text(form, 'id')
  const asked = text(form, 'kind')
  if (!UUID.test(id) || !Object.hasOwn(REMOVE, asked)) return refused({}, 'failed')
  const kind = asked as Removable
  const api = await apiForForm(form)
  if (typeof api === 'string') return refused({}, api)
  try {
    await REMOVE[kind](api.client, id, { reason: reasonOf(form) })
  } catch (cause) {
    logCaught('records.remove', cause)
    return explainRemoval(kind, cause)
  }
  const companyId = text(form, 'company_id')
  if ((kind === 'product' || kind === 'branch') && UUID.test(companyId)) {
    const href = companyHref(companyId, kind === 'branch' ? 'branches' : 'products')
    redirect({ href, locale: await getLocale() })
  }
  refresh()
  return { status: 'saved', sent: true }
}

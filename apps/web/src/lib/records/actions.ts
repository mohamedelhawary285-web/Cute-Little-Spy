'use server'

import { refresh } from 'next/cache'
import { getLocale } from 'next-intl/server'

import { redirect } from '@/i18n/navigation'
import { ApiError } from '@/lib/api/errors'

import { readAmount } from './input'
import { getApi } from './server'
import { companyHref, SOURCE_KINDS, UUID, type SaveState, type SourceKind } from './types'

/**
 * The writes of the product pages (spec 015 T101).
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

/**
 * Send a saved record on to review. A draft is in nobody's queue, so without
 * this the page would say "Awaiting review" about something no reviewer can
 * see. The record is saved either way; the answer says whether it was sent.
 */
async function send(
  api: Api,
  dimension: 'prices' | 'products',
  record: { id: string; review_state: string }
): Promise<SaveState> {
  const next = { draft: 'submitted', correction_requested: 'resubmitted' } as const
  const to = next[record.review_state as keyof typeof next]
  let sent = true
  if (to) {
    try {
      await api.client.call('transition_record_route_reviews__dimension___id__transition_post', {
        pathParams: { dimension, id: record.id },
        body: { to_state: to }
      })
    } catch {
      sent = false
    }
  }
  refresh()
  return { status: 'saved', sent }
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
    } else {
      await api.client.call('delete_price_prices__price_id__delete', {
        pathParams: { price_id: id },
        body
      })
    }
  } catch (cause) {
    const answer = explain(cause)
    // A product keeps the prices that were reviewed, so it cannot go.
    if (kind === 'product' && answer.status === 'error' && answer.code === 'forbidden') {
      return refused({}, 'productInUse')
    }
    return answer
  }
  const companyId = text(form, 'company_id')
  if (kind === 'product' && UUID.test(companyId)) {
    redirect({ href: companyHref(companyId), locale: await getLocale() })
  }
  refresh()
  return { status: 'saved', sent: true }
}

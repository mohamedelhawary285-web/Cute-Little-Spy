'use server'

import type { RegionCreate } from '@cute-little-spy/api-client'
import { refresh } from 'next/cache'

import { apiForForm } from '@/lib/account/form-tenant'
import type { ApiClient } from '@/lib/api/client'
import { UUID } from '@/lib/records/types'

import { explainRegion, readRegion, refused, type Answer } from './regions'
import { logCaught } from '@/lib/log'

/**
 * Adding, changing and deleting a region (spec 002 T076; FR-035). The API
 * decides who may do what. Every answer it gave refreshes the tree first, so a
 * message never describes an old one.
 */

async function act(
  form: FormData,
  deleting: boolean,
  write: (client: ApiClient) => Promise<unknown>
): Promise<Answer> {
  const api = await apiForForm(form)
  if (typeof api === 'string') return refused(api)
  try {
    await write(api.client)
  } catch (cause) {
    logCaught('admin.region', cause)
    refresh()
    return explainRegion(cause, deleting)
  }
  refresh()
  return { done: true }
}

/** With an `id` it changes that region, without one it adds a region. */
export async function saveRegion(form: FormData): Promise<Answer> {
  const read = readRegion(form)
  if ('problems' in read) return read
  const { body } = read
  const id = form.get('id')
  if (id === null) {
    if (!body.name_en || !body.name_ar || !body.country) return refused('failed')
    return act(form, false, (client) =>
      client.call('create_region_regions_post', { body: body as RegionCreate })
    )
  }
  if (typeof id !== 'string' || !UUID.test(id)) return refused('failed')
  if (!Object.keys(body).length) return { done: true }
  return act(form, false, (client) =>
    client.call('update_region_regions__id__patch', { pathParams: { id }, body })
  )
}

export async function deleteRegion(form: FormData): Promise<Answer> {
  const id = form.get('id')
  if (typeof id !== 'string' || !UUID.test(id)) return refused('failed')
  return act(form, true, (client) =>
    client.call('delete_region_regions__id__delete', { pathParams: { id } })
  )
}

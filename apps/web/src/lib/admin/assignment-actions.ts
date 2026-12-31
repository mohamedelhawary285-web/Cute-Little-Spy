'use server'

import { refresh } from 'next/cache'

import { apiForForm } from '@/lib/account/form-tenant'
import type { ApiClient } from '@/lib/api/client'
import { UUID } from '@/lib/records/types'

import { explainAssignment, readAssignment, refused, type Answer } from './assignments'
import { logCaught } from '@/lib/log'

/**
 * Assigning a region and withdrawing it (spec 002 T077; FR-036). The API
 * decides who may do what. Every answer it gave refreshes the page first, so a
 * message never describes an old list.
 */

async function act(
  form: FormData,
  withdrawing: boolean,
  write: (client: ApiClient) => Promise<unknown>
): Promise<Answer> {
  const api = await apiForForm(form)
  if (typeof api === 'string') return refused(api)
  try {
    await write(api.client)
  } catch (cause) {
    logCaught('admin.assignment', cause)
    refresh()
    return explainAssignment(cause, withdrawing)
  }
  refresh()
  return { done: true }
}

export async function assignRegion(form: FormData): Promise<Answer> {
  const read = readAssignment(form)
  if ('problems' in read) return read
  return act(form, false, (client) =>
    client.call('create_assignment_assignments_post', { body: read.body })
  )
}

export async function withdrawRegion(form: FormData): Promise<Answer> {
  const id = form.get('id')
  if (typeof id !== 'string' || !UUID.test(id)) return refused('failed')
  return act(form, true, (client) =>
    client.call('revoke_assignment_assignments__id__delete', { pathParams: { id } })
  )
}

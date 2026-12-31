'use server'

import { refresh } from 'next/cache'

import { apiForForm } from '@/lib/account/form-tenant'
import type { ApiClient } from '@/lib/api/client'
import { UUID } from '@/lib/records/types'

import {
  explain,
  readInvite,
  refused,
  type Answer,
  type InvitationStatus,
  type Problem
} from './invitations'
import { logCaught } from '@/lib/log'

/**
 * Inviting, sending again and revoking (spec 002 T047; FR-014, FR-019). The API
 * decides who may do what; these read a form, call it as the signed-in user and
 * say what happened. Neither an answer nor the log carries an address.
 */

/** After these the list on the page may be out of date. */
const STALE: readonly Problem[] = [
  'conflict',
  'exists',
  'forbidden',
  'member',
  'regions',
  'unknown'
]

async function change(
  form: FormData,
  write: (client: ApiClient) => Promise<unknown>,
  id?: string
): Promise<Answer> {
  const api = await apiForForm(form)
  if (typeof api === 'string') return refused(api)
  try {
    await write(api.client)
  } catch (cause) {
    logCaught('admin.invitation', cause)
    const refusal = explain(cause)
    if (id && refusal.problems.includes('conflict')) {
      refusal.status = await statusOf(api.client, id)
    }
    if (refusal.problems.some((problem) => STALE.includes(problem))) refresh()
    return refusal
  }
  refresh()
  return { done: true }
}

/** What an invitation is now. The API has no route for one, so its list is searched. */
async function statusOf(client: ApiClient, id: string): Promise<InvitationStatus | null> {
  const seen = new Set<string>()
  let cursor: string | null = null
  try {
    do {
      const page: {
        items: Array<{ id: string; status: InvitationStatus }>
        next_cursor: string | null
      } = await client.call('list_invitations_invitations_get', {
        query: { limit: 200, ...(cursor ? { cursor } : {}) }
      })
      const found = page.items.find((row) => row.id === id)
      if (found) return found.status
      cursor = page.next_cursor
      // A server that repeats a cursor must not hold the action forever.
    } while (cursor && !seen.has(cursor) && seen.add(cursor))
  } catch (cause) {
    logCaught('admin.invitation-status', cause)
    // The change was refused either way; only the reason stays general.
  }
  return null
}

export async function invite(form: FormData): Promise<Answer> {
  const read = readInvite(form)
  if ('problems' in read) return read
  return change(form, (client) =>
    client.call('create_invitation_invitations_post', { body: read.body })
  )
}

function idOf(form: FormData): string | null {
  const id = form.get('id')
  return typeof id === 'string' && UUID.test(id) ? id : null
}

export async function sendAgain(form: FormData): Promise<Answer> {
  const id = idOf(form)
  if (!id) return refused('failed')
  // The API leaves out regions deleted since, without saying so: they are counted.
  const planned = Number(form.get('planned')) || 0
  let kept = planned
  const answer = await change(
    form,
    async (client) => {
      const sent = await client.call('resend_invitation_invitations__id__resend_post', {
        pathParams: { id }
      })
      if (planned) kept = sent.pending_assignments.length
    },
    id
  )
  return 'done' in answer && kept < planned ? { done: true, dropped: planned - kept } : answer
}

export async function revoke(form: FormData): Promise<Answer> {
  const id = idOf(form)
  if (!id) return refused('failed')
  return change(
    form,
    (client) => client.call('revoke_invitation_invitations__id__delete', { pathParams: { id } }),
    id
  )
}

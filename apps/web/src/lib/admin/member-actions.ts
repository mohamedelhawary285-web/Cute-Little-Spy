'use server'

import { refresh } from 'next/cache'

import { apiForForm } from '@/lib/account/form-tenant'
import type { ApiClient } from '@/lib/api/client'
import { UUID } from '@/lib/records/types'

import { asRole } from './access'
import { explainMember, readRoleChange, refused, type Answer } from './members'
import { logCaught } from '@/lib/log'

/**
 * Changing a member's role, removing a member and handing over ownership (spec
 * 002 T072, T088; FR-032 to FR-034). The API decides who may do what; these read a form, call it as the
 * signed-in user and say what happened. Neither an answer nor the log carries an
 * address. Every answer the API gave refreshes the list first,
 * so a notice never describes stale state (T067 C2). `from` is the role the page
 * showed: a member who has another by now is not changed.
 */

async function act(
  form: FormData,
  unknown: 'unknown' | 'unknownRemove' | 'unknownTransfer',
  write: (client: ApiClient) => Promise<unknown>
): Promise<Answer> {
  const api = await apiForForm(form)
  if (typeof api === 'string') return refused(api)
  try {
    await write(api.client)
  } catch (cause) {
    logCaught('admin.member', cause)
    refresh()
    return explainMember(cause, unknown)
  }
  refresh()
  return { done: true }
}

function idOf(form: FormData): string | null {
  const id = form.get('id')
  return typeof id === 'string' && UUID.test(id) ? id : null
}

export async function changeMemberRole(form: FormData): Promise<Answer> {
  const read = readRoleChange(form)
  if ('problems' in read) return read
  const id = idOf(form)
  const seen = asRole(form.get('from'))
  if (!id || !seen) return refused('failed')
  return act(form, 'unknown', (client) =>
    client.call('change_member_role_members__user_id__patch', {
      pathParams: { user_id: id },
      body: { ...read.body, expected_role: seen }
    })
  )
}

export async function removeMember(form: FormData): Promise<Answer> {
  const id = idOf(form)
  const seen = asRole(form.get('from'))
  if (!id || !seen) return refused('failed')
  return act(form, 'unknownRemove', (client) =>
    client.call('remove_member_members__user_id__delete', {
      pathParams: { user_id: id },
      query: { expected_role: seen }
    })
  )
}

/** No role goes with it: the API refuses anybody who is no longer an Owner. */
export async function transferOwnership(form: FormData): Promise<Answer> {
  const id = idOf(form)
  if (!id) return refused('newOwner')
  return act(form, 'unknownTransfer', (client) =>
    client.call('transfer_ownership_members_transfer_ownership_post', { body: { to_user_id: id } })
  )
}

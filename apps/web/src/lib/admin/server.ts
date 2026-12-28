import 'server-only'

import type { Invitation, Member } from '@cute-little-spy/api-client'

import { getApi } from '@/lib/records/server'

import type { InvitationStatus } from './invitations'

/** The first pages of the list, newest first, and whether there are older ones. */
export async function getInvitations(
  status: InvitationStatus | null,
  pages: number
): Promise<{ items: Invitation[]; more: boolean }> {
  const api = await getApi()
  if (!api) throw new Error('Nobody is signed in.')
  const items: Invitation[] = []
  let cursor: string | null = null
  for (let page = 0; page < pages; page++) {
    const next: { items: Invitation[]; next_cursor: string | null } = await api.client.call(
      'list_invitations_invitations_get',
      { query: { limit: 50, ...(status ? { status } : {}), ...(cursor ? { cursor } : {}) } }
    )
    items.push(...next.items)
    cursor = next.next_cursor
    if (!cursor) break
  }
  return { items, more: cursor !== null }
}

/** The first pages of the members list, oldest first, and whether there are more. */
export async function getMembers(pages: number): Promise<{ items: Member[]; more: boolean }> {
  const api = await getApi()
  if (!api) throw new Error('Nobody is signed in.')
  const items: Member[] = []
  let cursor: string | null = null
  for (let page = 0; page < pages; page++) {
    const next: { items: Member[]; next_cursor: string | null } = await api.client.call(
      'list_members_members_get',
      { query: { limit: 50, ...(cursor ? { cursor } : {}) } }
    )
    items.push(...next.items)
    cursor = next.next_cursor
    if (!cursor) break
  }
  return { items, more: cursor !== null }
}

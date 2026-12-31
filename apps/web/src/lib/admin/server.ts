import 'server-only'

import type { AssignmentOut, Invitation, Member, RegionOut } from '@cute-little-spy/api-client'
import { cache } from 'react'

import { everyPage } from '@/lib/api/every-page'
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

/** All of them: for a choice that must not depend on how much of the list is open. */
export async function getEveryMember(): Promise<Member[]> {
  const api = await getApi()
  if (!api) throw new Error('Nobody is signed in.')
  return everyPage<Member>((query) => api.client.call('list_members_members_get', { query }))
}

/** Every region of the team, as the API gives them: flat, in no useful order. */
export const getAllRegions = cache(async (): Promise<RegionOut[]> => {
  const api = await getApi()
  if (!api) throw new Error('Nobody is signed in.')
  return everyPage<RegionOut>((query) => api.client.call('list_regions_regions_get', { query }))
})

/** Every member and every assignment, the withdrawn ones too: they are the history. */
export async function getAssignments(): Promise<{
  members: Member[]
  assignments: AssignmentOut[]
}> {
  const api = await getApi()
  if (!api) throw new Error('Nobody is signed in.')
  const [members, assignments] = await Promise.all([
    getEveryMember(),
    everyPage<AssignmentOut>((query) =>
      api.client.call('list_assignments_assignments_get', {
        query: { ...query, include_revoked: true }
      })
    )
  ])
  return { members, assignments }
}

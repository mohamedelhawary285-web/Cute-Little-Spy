import 'server-only'

import { createServerClient } from '@supabase/ssr'
import { cookies } from 'next/headers'
import { cache } from 'react'

import { getApi } from '@/lib/records/server'

import { membershipsIn, type Membership } from './enter'
import { logCaught } from '@/lib/log'

type Me = { name: string | null; memberships: Membership[] }

/**
 * The signed-in person's name, memberships and address (spec 002 T026/T027).
 * Null when it could not be read, which is not the same as being signed out.
 *
 * Memberships come from `GET /me`, which needs no tenant header and lists
 * suspended teams too. `/me` never returns the email address (it lives in
 * `auth.users`), so the address is read from Supabase's verified `getUser()`
 * — the same verified path the session itself is read by.
 */
export const getMe = cache(async (): Promise<Me | null> => {
  const api = await getApi()
  if (!api) return null
  try {
    const me = await api.client.call('read_me_me_get')
    const memberships = membershipsIn(me)
    if (!memberships) return null
    return { name: typeof me.full_name === 'string' ? me.full_name : null, memberships }
  } catch (cause) {
    logCaught('account.me', cause)
    return null
  }
})

export const getMyEmail = cache(async (): Promise<string | null> => {
  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL
  const supabasePublishableKey = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
  if (!supabaseUrl || !supabasePublishableKey) return null
  const store = await cookies()
  const supabase = createServerClient(supabaseUrl, supabasePublishableKey, {
    cookies: {
      getAll() {
        return store.getAll()
      },
      // Read-only here: refreshing and writing belong to proxy and actions.
      setAll() {}
    }
  })
  try {
    const { data, error } = await supabase.auth.getUser()
    if (error) logCaught('account.email', error)
    return data.user?.email ?? null
  } catch (cause) {
    logCaught('account.email', cause)
    return null
  }
})

/** Who is signed in, for "Signed in as": the name, or the address without one. */
export async function getSignedInAs(): Promise<string | null> {
  return (await getMe())?.name || (await getMyEmail())
}

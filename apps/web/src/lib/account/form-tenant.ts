import 'server-only'

import { getApi } from '@/lib/records/server'

type Api = NonNullable<Awaited<ReturnType<typeof getApi>>>

/**
 * The API for a save, or why nothing may be saved (spec 002 T063; R12, FR-041).
 *
 * Every form sends the team it was drawn for as `tenant`. The cookie holds the
 * team chosen last, perhaps in another tab: saving there would put one team's
 * record into another. A form that names no team is refused as well.
 */
export async function apiForForm(form: {
  get(name: string): unknown
}): Promise<Api | 'signedOut' | 'teamChanged'> {
  const api = await getApi()
  if (!api) return 'signedOut'
  return api.tenantId && form.get('tenant') === api.tenantId ? api : 'teamChanged'
}

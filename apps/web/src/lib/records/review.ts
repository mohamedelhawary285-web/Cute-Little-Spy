import 'server-only'

import type { ApiClient } from '@/lib/api/client'
import { logCaught } from '@/lib/log'

export type Dimension =
  'companies' | 'prices' | 'products' | 'locations' | 'store-images' | 'campaigns' | 'promotions'
export type Saved = { id: string; review_state: string }

/**
 * Send a saved record on to review. A draft is in nobody's queue, so without
 * this the page would say "Awaiting review" about something no reviewer can
 * see. The record is saved either way; the answer says whether it was sent.
 */
export async function sendForReview(
  client: ApiClient,
  dimension: Dimension,
  record: Saved
): Promise<boolean> {
  const next = { draft: 'submitted', correction_requested: 'resubmitted' } as const
  const to = next[record.review_state as keyof typeof next]
  if (!to) return true
  try {
    await client.call('transition_record_route_reviews__dimension___id__transition_post', {
      pathParams: { dimension, id: record.id },
      body: { to_state: to }
    })
    return true
  } catch (cause) {
    logCaught('records.review', cause)
    return false
  }
}

import { logCaught } from '@/lib/log'

/**
 * The category control's options (spec 015 T019).
 *
 * `GET /product-categories` is cursor-paged, so one request loads at most one
 * page and the control would silently offer only the first. This helper
 * follows `next_cursor` until it is null, asking for the maximum page size
 * (200), so every category the caller may see reaches the control.
 *
 * Two guards, both from the screen's contract:
 *
 * - a cursor that REPEATS stops the walk. A server that hands back the same
 *   cursor forever must not spin the page forever.
 * - a failed request keeps the previous behaviour: an empty list, not a
 *   failed page. The control still renders its "all categories" option.
 */

/** One item of `GET /product-categories` -- the fields the control needs. */
export type CategoryOption = {
  id: string
  name: string
}

type CategoryPage = {
  items: ReadonlyArray<CategoryOption>
  next_cursor: string | null
}

/**
 * The one operation this helper uses, structurally typed so the real client
 * (and a test double) both satisfy it without restating the transport.
 */
export type CategoryClient = {
  call: (
    operation: 'list_product_categories_product_categories_get',
    init: { query: { limit: number; cursor?: string } }
  ) => Promise<CategoryPage>
}

/** The contract's maximum page size (`limit` is at most 200). */
export const CATEGORY_PAGE_SIZE = 200

export async function loadAllCategories(client: CategoryClient): Promise<CategoryOption[]> {
  const categories: CategoryOption[] = []
  const seen = new Set<string>()
  let cursor: string | null = null
  try {
    for (;;) {
      const page = await client.call('list_product_categories_product_categories_get', {
        query: { limit: CATEGORY_PAGE_SIZE, ...(cursor ? { cursor } : {}) }
      })
      categories.push(...page.items.map((item) => ({ id: item.id, name: item.name })))
      const next = page.next_cursor ?? null
      if (!next) return categories
      if (seen.has(next)) return categories
      seen.add(next)
      cursor = next
    }
  } catch (cause) {
    logCaught('analysis.categories', cause)
    return []
  }
}

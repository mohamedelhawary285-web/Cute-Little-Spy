import { describe, expect, it, vi } from 'vitest'

import {
  CATEGORY_PAGE_SIZE,
  type CategoryClient,
  loadAllCategories
} from '@/lib/analysis/categories'

const OPERATION = 'list_product_categories_product_categories_get'

function clientReturning(
  ...pages: Array<{ items: Array<{ id: string; name: string }>; next_cursor: string | null }>
): CategoryClient & { call: ReturnType<typeof vi.fn> } {
  let index = 0
  return {
    call: vi.fn(async () => pages[Math.min(index++, pages.length - 1)])
  } as CategoryClient & { call: ReturnType<typeof vi.fn> }
}

describe('loadAllCategories', () => {
  it('loads a second page by following next_cursor', async () => {
    const client = clientReturning(
      { items: [{ id: 'cat-1', name: 'Alpha' }], next_cursor: 'cursor-1' },
      { items: [{ id: 'cat-2', name: 'Beta' }], next_cursor: null }
    )

    await expect(loadAllCategories(client)).resolves.toEqual([
      { id: 'cat-1', name: 'Alpha' },
      { id: 'cat-2', name: 'Beta' }
    ])

    expect(client.call).toHaveBeenCalledTimes(2)
    expect(client.call).toHaveBeenNthCalledWith(1, OPERATION, {
      query: { limit: CATEGORY_PAGE_SIZE }
    })
    expect(client.call).toHaveBeenNthCalledWith(2, OPERATION, {
      query: { limit: CATEGORY_PAGE_SIZE, cursor: 'cursor-1' }
    })
  })

  it('stops when a cursor repeats instead of looping forever', async () => {
    const client = clientReturning(
      { items: [{ id: 'cat-1', name: 'Alpha' }], next_cursor: 'cursor-1' },
      { items: [{ id: 'cat-2', name: 'Beta' }], next_cursor: 'cursor-1' }
    )

    const categories = await loadAllCategories(client)

    expect(categories.map((c) => c.id)).toEqual(['cat-1', 'cat-2'])
    expect(client.call).toHaveBeenCalledTimes(2)
  })

  it('answers an empty list when a request fails', async () => {
    const client: CategoryClient = { call: vi.fn(async () => Promise.reject(new Error('boom'))) }

    await expect(loadAllCategories(client)).resolves.toEqual([])
  })
})

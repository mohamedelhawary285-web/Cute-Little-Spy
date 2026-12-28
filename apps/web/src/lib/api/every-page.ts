/** All the rows of a list the API gives in pages. */
export async function everyPage<T>(
  read: (query: {
    limit: number
    cursor?: string
  }) => Promise<{ items: T[]; next_cursor: string | null }>
): Promise<T[]> {
  const found: T[] = []
  const seen = new Set<string>()
  let cursor: string | null = null
  do {
    const page: { items: T[]; next_cursor: string | null } = await read({
      limit: 200,
      ...(cursor ? { cursor } : {})
    })
    found.push(...page.items)
    cursor = page.next_cursor
    // A server that repeats a cursor must not hold the page forever.
  } while (cursor && !seen.has(cursor) && seen.add(cursor))
  return found
}

'use client'

import { useEffect } from 'react'

/**
 * Goes to the record the address names. The browser does this only for a page
 * it loads itself; after a link inside the app the list arrives later than the
 * address, and nothing would move.
 */
export function OpenAt() {
  useEffect(() => {
    const id = window.location.hash.slice(1)
    if (id) document.getElementById(id)?.focus()
  }, [])
  return null
}

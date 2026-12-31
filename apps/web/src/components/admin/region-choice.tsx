'use client'

import { useState, type CSSProperties, type ReactNode } from 'react'

import { findRegions, type RegionRow } from '@/lib/admin/region-tree'
import { cn } from '@/lib/utils'

import { BOX } from './admin-dialog'
import { SearchField } from './admin-fields'

/**
 * The regions of a dialog, in their order, with a search. What is chosen stays
 * in sight whatever is searched for, so that nothing is sent unseen.
 */
export function RegionChoice({
  rows,
  find,
  noMatch,
  isChosen,
  invalid,
  children
}: {
  rows: RegionRow[]
  find: string
  noMatch: (search: string) => string
  isChosen: (row: RegionRow) => boolean
  invalid: boolean
  children: (row: RegionRow) => ReactNode
}) {
  const [search, setSearch] = useState('')
  // Chosen when the search was typed: such a row stays when it is unticked, or
  // the box under the person's finger would vanish and take the focus with it.
  const [stay, setStay] = useState<ReadonlySet<string>>(new Set())
  const found = new Set(findRegions(rows, search))
  const shown = rows.filter((row) => found.has(row) || isChosen(row) || stay.has(row.id))
  return (
    <div className="flex flex-col gap-3">
      <SearchField
        label={find}
        value={search}
        onSearch={(value) => {
          setSearch(value)
          setStay(new Set(rows.filter(isChosen).map((row) => row.id)))
        }}
      />
      {found.size ? null : (
        <p role="status" className="text-account-sm">
          {noMatch(search.trim())}
        </p>
      )}
      {shown.length ? (
        <div
          className={cn(
            BOX,
            'max-h-90 divide-y divide-border overflow-y-auto',
            invalid && 'border-2 border-foreground'
          )}
        >
          {shown.map((row) => (
            <div
              key={row.id}
              style={
                {
                  '--level': row.level,
                  paddingInlineStart: 'calc(var(--spacing) * 4 + var(--level) * var(--step))'
                } as CSSProperties
              }
              className="flex min-h-12 items-center justify-between gap-3 py-0.5 pe-4 [--step:--spacing(4)] sm:[--step:--spacing(6)]"
            >
              {children(row)}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}

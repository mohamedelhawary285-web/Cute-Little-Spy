'use client'

import { useLocale, useTranslations } from 'next-intl'
import { useRef, useState, type CSSProperties } from 'react'

import { ACCOUNT_LINK, accountButton } from '@/components/account/account-ui'
import { Icon } from '@/components/ui/icon'
import { findRegions, type RegionRow } from '@/lib/admin/region-tree'
import { cn } from '@/lib/utils'

import { SearchField } from './admin-fields'
import { useRegionsBoard } from './regions-board'

const ROW_ACTION = cn(ACCOUNT_LINK, 'text-account-sm whitespace-nowrap')
const NONE: ReadonlySet<string> = new Set()

/**
 * The regions as nested lists, so that the levels are read out too (spec 002
 * T076). A search opens everything it found; the tree is as it was afterwards.
 */
export function RegionTree({ canChange }: { canChange: boolean }) {
  const t = useTranslations('Admin.regions')
  const { rows } = useRegionsBoard()
  const field = useRef<HTMLInputElement>(null)
  const [search, setSearch] = useState('')
  const [closed, setClosed] = useState(NONE)
  const [closedFound, setClosedFound] = useState(NONE)

  const searching = search.trim() !== ''
  const found = findRegions(rows, search)
  const inside = new Map<string | null, RegionRow[]>()
  for (const row of found) inside.set(row.parentId, [...(inside.get(row.parentId) ?? []), row])
  const folded = searching ? closedFound : closed
  const fold = (id: string) =>
    (searching ? setClosedFound : setClosed)((before) => {
      const next = new Set(before)
      if (!next.delete(id)) next.add(id)
      return next
    })
  const find = (value: string) => {
    setSearch(value)
    setClosedFound(NONE)
  }

  return (
    <>
      <div className="w-full max-w-105">
        <SearchField ref={field} label={t('find')} value={search} onSearch={find} />
      </div>
      {found.length ? (
        <div className="border-b border-border">
          <Level
            rows={inside.get(null) ?? []}
            inside={inside}
            folded={folded}
            onFold={fold}
            canChange={canChange}
          />
        </div>
      ) : (
        <div className="flex flex-col items-center gap-4 text-center">
          <p role="status" className="text-account-lg font-semibold">
            {t('noMatch', { search: search.trim() })}
          </p>
          <button
            type="button"
            onClick={() => {
              find('')
              field.current?.focus()
            }}
            className={accountButton('quiet')}
          >
            {t('showAll')}
          </button>
        </div>
      )}
    </>
  )
}

type LevelProps = {
  rows: RegionRow[]
  inside: ReadonlyMap<string | null, RegionRow[]>
  folded: ReadonlySet<string>
  onFold: (id: string) => void
  canChange: boolean
}

function Level({ rows, ...shared }: LevelProps) {
  const t = useTranslations('Admin.regions')
  const locale = useLocale()
  const { inside, folded, onFold, canChange } = shared
  return (
    <ul>
      {rows.map((row) => {
        const below = inside.get(row.id)
        const open = !folded.has(row.id)
        return (
          <li key={row.id}>
            <div
              style={
                {
                  '--level': row.level,
                  paddingInlineStart: 'calc(var(--level) * var(--step))'
                } as CSSProperties
              }
              className="flex flex-col border-t border-border py-1 [--step:--spacing(5)] lg:min-h-13 lg:flex-row lg:items-center lg:justify-between lg:gap-4 lg:py-0 lg:[--step:--spacing(9)]"
            >
              <div className="flex min-h-11 min-w-0 items-center">
                {below ? (
                  <button
                    type="button"
                    aria-expanded={open}
                    aria-label={t('fold', { region: row.name })}
                    onClick={() => onFold(row.id)}
                    className="-ms-3 flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-full focus-visible:outline-3 focus-visible:-outline-offset-3 focus-visible:outline-muted-foreground"
                  >
                    <Icon
                      name="open"
                      className={cn('size-5', !open && '-rotate-90 rtl:rotate-90')}
                    />
                  </button>
                ) : (
                  <span className="w-8 shrink-0" />
                )}
                <span className="flex min-w-0 flex-wrap items-baseline gap-x-2.5">
                  <bdi className={cn('wrap-anywhere', row.level === 0 && 'font-semibold')}>
                    {row.name}
                  </bdi>
                  <bdi
                    lang={locale === 'ar' ? 'en' : 'ar'}
                    className="text-account-sm wrap-anywhere text-muted-foreground"
                  >
                    {row.other}
                  </bdi>
                </span>
              </div>
              {canChange ? <Actions row={row} /> : null}
            </div>
            {below && open ? <Level rows={below} {...shared} /> : null}
          </li>
        )
      })}
    </ul>
  )
}

function Actions({ row }: { row: RegionRow }) {
  const t = useTranslations('Admin.regions')
  const { show } = useRegionsBoard()
  const action = (label: string, open: Parameters<typeof show>[1]) => (
    <button
      type="button"
      aria-haspopup="dialog"
      aria-label={t('actionFor', { action: label, region: row.name })}
      onClick={(event) => show(event.currentTarget, open)}
      className={ROW_ACTION}
    >
      {label}
    </button>
  )
  return (
    <div className="-mt-1.5 flex shrink-0 flex-wrap gap-x-5 ps-8 lg:mt-0 lg:ps-0">
      {action(t('below'), { kind: 'add', parentId: row.id })}
      {action(t('edit'), { kind: 'edit', region: row })}
      {action(t('remove'), { kind: 'delete', region: row })}
    </div>
  )
}

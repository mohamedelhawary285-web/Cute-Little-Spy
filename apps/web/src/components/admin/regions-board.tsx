'use client'

import { useTranslations } from 'next-intl'
import { createContext, use, useMemo, type ReactNode, type RefObject } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { Icon } from '@/components/ui/icon'
import type { RegionRow } from '@/lib/admin/region-tree'
import type { Problem } from '@/lib/admin/regions'

import { NoticeSlot, useBoardState } from './board-parts'
import { DeleteRegionDialog } from './delete-region-dialog'
import { RegionDialog } from './region-dialog'

/** The team the page was opened for: every change names it (FR-041). */
export type Team = { id: string; country: string }

export type Notice =
  | {
      done: 'added' | 'addedInside' | 'moved' | 'movedTop' | 'saved' | 'deleted'
      region: string
      parent?: string
    }
  | { problem: Problem; region: string }

type Open =
  { kind: 'add'; parentId: string | null } | { kind: 'edit' | 'delete'; region: RegionRow }

type Board = {
  rows: RegionRow[]
  notice: Notice | null
  noticeRef: RefObject<HTMLDivElement | null>
  show: (opener: HTMLElement, open: Open) => void
}

const BoardContext = createContext<Board | null>(null)

export function useRegionsBoard(): Board {
  const board = use(BoardContext)
  if (!board) throw new Error('useRegionsBoard is for the parts of the regions page.')
  return board
}

/** The tree, the one dialog that is open, and the last message (spec 002 T076). */
export function RegionsBoard({
  team,
  rows,
  children
}: {
  team: Team
  rows: RegionRow[]
  children: ReactNode
}) {
  const { open, notice, noticeRef, setNotice, show, close } = useBoardState<Open, Notice>()
  const board = useMemo(() => ({ rows, notice, noticeRef, show }), [rows, notice, noticeRef, show])
  const shared = { team, onClose: close, onNotice: setNotice }
  return (
    <BoardContext value={board}>
      {children}
      {open?.kind === 'add' ? (
        <RegionDialog {...shared} rows={rows} region={null} startIn={open.parentId} />
      ) : null}
      {open?.kind === 'edit' ? (
        <RegionDialog {...shared} rows={rows} region={open.region} startIn={open.region.parentId} />
      ) : null}
      {open?.kind === 'delete' ? <DeleteRegionDialog {...shared} region={open.region} /> : null}
    </BoardContext>
  )
}

export function AddRegionButton({ className }: { className?: string }) {
  const t = useTranslations('Admin.regions')
  const { show } = useRegionsBoard()
  return (
    <button
      type="button"
      aria-haspopup="dialog"
      onClick={(event) => show(event.currentTarget, { kind: 'add', parentId: null })}
      className={accountButton('primary', className)}
    >
      <Icon name="plus" className="size-5" />
      {t('new')}
    </button>
  )
}

export function RegionsNotice() {
  const words = useRegionWords()
  const t = useTranslations('Admin.regions')
  const { notice, noticeRef } = useRegionsBoard()
  return (
    <NoticeSlot
      ref={noticeRef}
      done={
        notice && 'done' in notice
          ? t.rich(`done.${notice.done}`, {
              region: () => <bdi>{notice.region}</bdi>,
              parent: () => <bdi>{notice.parent}</bdi>
            })
          : null
      }
      problem={notice && 'problem' in notice ? words(notice.problem, notice.region) : null}
    />
  )
}

/** The words for a refusal. The API's own text is never shown. */
export function useRegionWords() {
  const t = useTranslations('Admin.regions')
  return (problem: Problem, name: string): ReactNode =>
    t.rich(`problems.${problem === 'nameEn' || problem === 'nameAr' ? 'names' : problem}`, {
      region: () => <bdi>{name}</bdi>
    })
}

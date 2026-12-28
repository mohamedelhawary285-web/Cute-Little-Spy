'use client'

import { useTranslations } from 'next-intl'
import {
  createContext,
  use,
  useLayoutEffect,
  useMemo,
  useRef,
  type ReactNode,
  type RefObject
} from 'react'

import { ACCOUNT_LINK } from '@/components/account/account-ui'
import type { Held, Person, Problem } from '@/lib/admin/assignments'
import type { RegionRow } from '@/lib/admin/region-tree'
import { cn } from '@/lib/utils'

import { AssignDialog } from './assign-dialog'
import { NoticeSlot, useBoardState } from './board-parts'
import { WithdrawDialog } from './withdraw-dialog'

/** The team the page was opened for: every change names it (FR-041). */
export type Team = { id: string }

export type Notice =
  | { done: 'assigned' | 'withdrawn'; person: string; region: string }
  | { problem: Problem; person: string }

type Open = { kind: 'assign'; person: Person } | { kind: 'withdraw'; held: Held }

type Board = {
  notice: Notice | null
  noticeRef: RefObject<HTMLDivElement | null>
  show: (opener: HTMLElement, open: Open) => void
  keepFocus: () => void
}

const BoardContext = createContext<Board | null>(null)

function useAssignmentsBoard(): Board {
  const board = use(BoardContext)
  if (!board) throw new Error('useAssignmentsBoard is for the parts of the assignments page.')
  return board
}

/** The one dialog that is open and the last message (spec 002 T077). */
export function AssignmentsBoard({
  team,
  rows,
  people,
  children
}: {
  team: Team
  rows: RegionRow[]
  people: Person[]
  children: ReactNode
}) {
  const { open, notice, noticeRef, setNotice, show, close, keepFocus } = useBoardState<
    Open,
    Notice
  >()
  const board = useMemo(
    () => ({ notice, noticeRef, show, keepFocus }),
    [notice, noticeRef, show, keepFocus]
  )
  const shared = { team, onClose: close, onNotice: setNotice }
  return (
    <BoardContext value={board}>
      {children}
      {open?.kind === 'assign' ? (
        <AssignDialog
          {...shared}
          rows={rows}
          // As the page has it now: somebody else may have assigned a region.
          person={people.find(({ id }) => id === open.person.id) ?? open.person}
        />
      ) : null}
      {open?.kind === 'withdraw' ? <WithdrawDialog {...shared} held={open.held} /> : null}
    </BoardContext>
  )
}

export function AssignmentsNotice() {
  const words = useAssignmentWords()
  const t = useTranslations('Admin.assignments')
  const { notice, noticeRef } = useAssignmentsBoard()
  return (
    <NoticeSlot
      ref={noticeRef}
      done={
        notice && 'done' in notice
          ? t.rich(`done.${notice.done}`, {
              person: () => <bdi>{notice.person}</bdi>,
              region: () => <bdi>{notice.region}</bdi>
            })
          : null
      }
      problem={notice && 'problem' in notice ? words(notice.problem, notice.person) : null}
    />
  )
}

/** The words for a refusal. The API's own text is never shown. */
export function useAssignmentWords() {
  const t = useTranslations('Admin.assignments')
  return (problem: Problem, person: string): ReactNode =>
    t.rich(`problems.${problem}`, { person: () => <bdi>{person}</bdi> })
}

/** The name of a person, or their address, or words for a person without either. */
export function usePersonName() {
  const t = useTranslations('Admin.members')
  return (person: string | null) => person ?? t('noEmail')
}

function RowButton({ label, name, open }: { label: string; name: string; open: Open }) {
  const { show, keepFocus } = useAssignmentsBoard()
  const button = useRef<HTMLButtonElement>(null)
  useLayoutEffect(() => {
    const here = button.current
    // The row goes, and the focus perhaps with it.
    return () => {
      if (here === document.activeElement) keepFocus()
    }
  }, [keepFocus])
  return (
    <button
      ref={button}
      type="button"
      aria-haspopup="dialog"
      aria-label={name}
      onClick={(event) => show(event.currentTarget, open)}
      className={cn(ACCOUNT_LINK, 'text-account-sm whitespace-nowrap')}
    >
      {label}
    </button>
  )
}

export function AssignButton({ person }: { person: Person }) {
  const t = useTranslations('Admin.assignments')
  const nameOf = usePersonName()
  const label = t('assign')
  return (
    <RowButton
      label={label}
      name={t('actionFor', { action: label, person: nameOf(person.name ?? person.email) })}
      open={{ kind: 'assign', person }}
    />
  )
}

export function WithdrawButton({ held }: { held: Held }) {
  const t = useTranslations('Admin.assignments')
  const nameOf = usePersonName()
  const label = t('withdraw')
  return (
    <RowButton
      label={label}
      name={t('withdrawFor', { action: label, region: held.region, person: nameOf(held.person) })}
      open={{ kind: 'withdraw', held }}
    />
  )
}

'use client'

import { createContext, use, useMemo, type ReactNode, type RefObject } from 'react'

import type { MemberTarget, Notice, Team, Transfer } from '@/lib/admin/members'

import { useBoardState } from './board-parts'
import { RemoveMemberDialog } from './remove-member-dialog'
import { RoleChangeDialog } from './role-change-dialog'
import { TransferDialog } from './transfer-dialog'

type Board = {
  team: Team
  notice: Notice | null
  noticeRef: RefObject<HTMLDivElement | null>
  openChange: (opener: HTMLElement, target: MemberTarget) => void
  openRemove: (opener: HTMLElement, target: MemberTarget) => void
  openTransfer: (opener: HTMLElement, transfer: Transfer) => void
  /** Called when a control goes: the focus must not be lost with it. */
  keepFocus: () => void
}

const BoardContext = createContext<Board | null>(null)

export function useMembersBoard(): Board {
  const board = use(BoardContext)
  if (!board) throw new Error('useMembersBoard is for the parts of the members page.')
  return board
}

type Open =
  { kind: 'change' | 'remove'; target: MemberTarget } | { kind: 'transfer'; transfer: Transfer }

/**
 * What the parts of the page share: the one dialog that is open, the last
 * message, and where the focus goes. The list itself stays on the server.
 */
export function MembersBoard({ team, children }: { team: Team; children: ReactNode }) {
  const { open, notice, noticeRef, setNotice, show, close, keepFocus } = useBoardState<
    Open,
    Notice
  >()

  const board = useMemo<Board>(
    () => ({
      team,
      notice,
      noticeRef,
      openChange: (from, target) => show(from, { kind: 'change', target }),
      openRemove: (from, target) => show(from, { kind: 'remove', target }),
      openTransfer: (from, transfer) => show(from, { kind: 'transfer', transfer }),
      keepFocus
    }),
    [team, notice, noticeRef, show, keepFocus]
  )

  return (
    <BoardContext value={board}>
      {children}
      {open?.kind === 'change' ? (
        <RoleChangeDialog team={team} target={open.target} onClose={close} onNotice={setNotice} />
      ) : null}
      {open?.kind === 'remove' ? (
        <RemoveMemberDialog team={team} target={open.target} onClose={close} onNotice={setNotice} />
      ) : null}
      {open?.kind === 'transfer' ? (
        <TransferDialog team={team} transfer={open.transfer} onClose={close} onNotice={setNotice} />
      ) : null}
    </BoardContext>
  )
}

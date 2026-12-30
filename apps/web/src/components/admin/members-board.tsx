'use client'

import { createContext, use, useCallback, useMemo, useRef, useState, type ReactNode } from 'react'

import type { Role } from '@/lib/admin/access'
import type { Refusal, Transfer } from '@/lib/admin/members'

import { RemoveMemberDialog } from './remove-member-dialog'
import { RoleChangeDialog } from './role-change-dialog'
import { TransferDialog } from './transfer-dialog'

/** The team the page was opened for: every change names it (FR-041). */
export type Team = { id: string; name: string | null }

/** A member that can be acted on, as the dialogs need them. */
export type MemberTarget = {
  id: string
  person: string
  role: Role
  assignmentCount: number
  self: boolean
  offeredRoles: Role[]
}

export type Notice =
  | { done: 'changed'; person: string; role: Role }
  | { done: 'removed' | 'transferred'; person: string }
  | { refusal: Refusal; person: string }

type Board = {
  team: Team
  notice: Notice | null
  noticeRef: React.RefObject<HTMLDivElement | null>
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
  const [open, setOpen] = useState<Open | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  const opener = useRef<HTMLElement | null>(null)
  const noticeRef = useRef<HTMLDivElement>(null)

  const keepFocus = useCallback(() => {
    // After the page has changed: only then is it known whether the focus went.
    setTimeout(() => {
      if (document.activeElement === document.body) noticeRef.current?.focus()
    })
  }, [])

  const show = useCallback((from: HTMLElement, next: Open) => {
    opener.current = from
    setNotice(null)
    setOpen(next)
  }, [])

  const close = useCallback(() => {
    setOpen(null)
    // Said again here, because Safari does not focus a button that is pressed.
    if (opener.current?.isConnected) opener.current.focus()
    keepFocus()
  }, [keepFocus])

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
    [team, notice, show, keepFocus]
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

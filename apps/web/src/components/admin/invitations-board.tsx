'use client'

import { createContext, use, useCallback, useMemo, useRef, useState, type ReactNode } from 'react'

import type { Role } from '@/lib/admin/access'
import { sendAgain } from '@/lib/admin/invitation-actions'
import {
  refused,
  type Answer,
  type EmailLocale,
  type InvitationRow,
  type Refusal
} from '@/lib/admin/invitations'
import type { RegionRow } from '@/lib/admin/region-tree'

import { InvitationDialog } from './invitation-dialog'
import { RevokeDialog } from './revoke-dialog'

/** The team the page was opened for: every change names it (FR-041). */
export type Team = { id: string; name: string; timezone: string; defaultLocale: EmailLocale }

/** An invitation that can be acted on: one whose address is known. */
export type Target = Pick<InvitationRow, 'id' | 'planned'> & { email: string }

export type Notice =
  | {
      done: 'invited' | 'again' | 'revoked'
      email: string
      /** Planned regions that no longer exist and were left out. */
      dropped?: number
    }
  | { refusal: Refusal; email: string; revoking?: boolean }

type Board = {
  team: Team
  notice: Notice | null
  noticeRef: React.RefObject<HTMLDivElement | null>
  /** The invitation being sent again. */
  sending: string | null
  openInvite: (opener: HTMLElement) => void
  openRevoke: (opener: HTMLElement, target: Target) => void
  resend: (target: Target) => void
  /** Called when a control goes: the focus must not be lost with it. */
  keepFocus: () => void
}

const BoardContext = createContext<Board | null>(null)

export function useBoard(): Board {
  const board = use(BoardContext)
  if (!board) throw new Error('useBoard is for the parts of the invitations page.')
  return board
}

type Open = { kind: 'invite' } | { kind: 'revoke'; target: Target }

/**
 * What the parts of the page share: the one dialog that is open, the last
 * message, and where the focus goes. The list itself stays on the server.
 */
export function InvitationsBoard({
  team,
  roles,
  regions,
  children
}: {
  team: Team
  roles: Role[]
  /** For the dialog, which waits for them; null when they did not load. */
  regions: Promise<RegionRow[] | null>
  children: ReactNode
}) {
  const [open, setOpen] = useState<Open | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  const [sending, setSending] = useState<string | null>(null)
  const opener = useRef<HTMLElement | null>(null)
  const noticeRef = useRef<HTMLDivElement>(null)
  const busy = useRef(false)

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

  const resend = useCallback(
    async (target: Target) => {
      // Every email counts towards the hourly limit, so a second press sends nothing.
      if (busy.current) return
      busy.current = true
      setNotice(null)
      setSending(target.id)
      const form = new FormData()
      form.set('tenant', team.id)
      form.set('id', target.id)
      form.set('planned', String(target.planned))
      const answer: Answer = await sendAgain(form).catch(() => refused('unknown'))
      busy.current = false
      setSending(null)
      setNotice(
        'done' in answer
          ? { done: 'again', email: target.email, dropped: answer.dropped }
          : { refusal: answer, email: target.email }
      )
    },
    [team.id]
  )

  const board = useMemo<Board>(
    () => ({
      team,
      notice,
      noticeRef,
      sending,
      openInvite: (from) => show(from, { kind: 'invite' }),
      openRevoke: (from, target) => show(from, { kind: 'revoke', target }),
      resend,
      keepFocus
    }),
    [team, notice, sending, show, resend, keepFocus]
  )

  return (
    <BoardContext value={board}>
      {children}
      {open?.kind === 'invite' ? (
        <InvitationDialog
          team={team}
          roles={roles}
          regions={regions}
          onClose={close}
          onNotice={setNotice}
        />
      ) : null}
      {open?.kind === 'revoke' ? (
        <RevokeDialog team={team} target={open.target} onClose={close} onNotice={setNotice} />
      ) : null}
    </BoardContext>
  )
}

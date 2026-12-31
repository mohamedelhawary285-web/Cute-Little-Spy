'use client'

import {
  createContext,
  use,
  useCallback,
  useMemo,
  useRef,
  useState,
  type ReactNode,
  type RefObject
} from 'react'

import type { Role } from '@/lib/admin/access'
import { sendAgain } from '@/lib/admin/invitation-actions'
import { refused, type Answer } from '@/lib/admin/invitations'
import type { RegionRow } from '@/lib/admin/region-tree'

import { useBoardState } from './board-parts'
import { InvitationDialog } from './invitation-dialog'
import type { Notice, Target, Team } from './invitation-words'
import { RevokeDialog } from './revoke-dialog'

type Board = {
  team: Team
  notice: Notice | null
  noticeRef: RefObject<HTMLDivElement | null>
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
  const { open, notice, noticeRef, setNotice, show, close, keepFocus } = useBoardState<
    Open,
    Notice
  >()
  const [sending, setSending] = useState<string | null>(null)
  const busy = useRef(false)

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
    [team.id, setNotice]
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
    [team, notice, noticeRef, sending, show, resend, keepFocus]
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

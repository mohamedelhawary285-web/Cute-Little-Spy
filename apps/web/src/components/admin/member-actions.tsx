'use client'

import { useTranslations } from 'next-intl'
import { useEffect, useRef } from 'react'

import { ACCOUNT_LINK } from '@/components/account/account-ui'
import { Link } from '@/i18n/navigation'
import type { MemberRow, MemberTarget, Transfer } from '@/lib/admin/members'
import { cn } from '@/lib/utils'

import { NoticeSlot, useKeptFocus } from './board-parts'
import { useMembersBoard } from './members-board'

/** The parts of the members page that answer a press. */

const ROW_ACTION = cn(ACCOUNT_LINK, 'gap-1.5 text-account-sm whitespace-nowrap')

export function MembersNotice() {
  const t = useTranslations('Admin.members')
  const role = useTranslations('Account.roles')
  const { notice, noticeRef } = useMembersBoard()
  const problem = notice && 'refusal' in notice ? notice.refusal.problems[0] : undefined
  return (
    <NoticeSlot
      ref={noticeRef}
      done={
        notice && 'done' in notice
          ? 'role' in notice
            ? t.rich('done.changed', {
                person: () => <bdi>{notice.person}</bdi>,
                role: role(notice.role)
              })
            : t.rich(`done.${notice.done}`, { person: () => <bdi>{notice.person}</bdi> })
          : null
      }
      problem={problem ? t(`problems.${problem}`) : null}
    />
  )
}

const targetOf = (row: MemberRow, noEmail: string): MemberTarget => ({
  id: row.id,
  person: row.name ?? row.email ?? noEmail,
  role: row.role,
  assignmentCount: row.assignmentCount,
  self: row.self,
  offeredRoles: row.offeredRoles
})

/** Gone after a handover, while the rest of the row stays. */
function TransferButton({ transfer }: { transfer: Transfer }) {
  const t = useTranslations('Admin.members')
  const { openTransfer, keepFocus } = useMembersBoard()
  const button = useKeptFocus<HTMLButtonElement>(keepFocus)
  return (
    <button
      ref={button}
      type="button"
      aria-haspopup="dialog"
      onClick={(event) => openTransfer(event.currentTarget, transfer)}
      className={ROW_ACTION}
    >
      {t('transfer')}
    </button>
  )
}

/** Each of them asks first. Nothing is rendered without the right. */
export function MemberRowActions({
  row,
  transfer
}: {
  row: MemberRow
  /** On the Owner's own row only. */
  transfer: Transfer | null
}) {
  const t = useTranslations('Admin.members')
  const { openChange, openRemove, keepFocus } = useMembersBoard()
  const box = useKeptFocus<HTMLDivElement>(keepFocus)

  const target = targetOf(row, t('noEmail'))
  const named = (action: string) => t('actionFor', { action, person: target.person })
  return (
    <div ref={box} className="flex flex-wrap gap-x-6 xl:gap-x-5">
      <button
        type="button"
        aria-haspopup="dialog"
        aria-label={named(t('changeRole'))}
        onClick={(event) => openChange(event.currentTarget, target)}
        className={ROW_ACTION}
      >
        {t('changeRole')}
      </button>
      <button
        type="button"
        aria-haspopup="dialog"
        aria-label={named(t('remove'))}
        onClick={(event) => openRemove(event.currentTarget, target)}
        className={ROW_ACTION}
      >
        {t('remove')}
      </button>
      {transfer ? <TransferButton transfer={transfer} /> : null}
    </div>
  )
}

/**
 * Opens one more page of the list. The focus then goes to the first row that
 * came with it, because this link may be gone.
 */
export function ShowMoreMembers({
  href,
  shown,
  label
}: {
  href: string | null
  shown: number
  /** Where the list is not of members. */
  label?: string
}) {
  const t = useTranslations('Admin.members')
  const asked = useRef<number | null>(null)

  useEffect(() => {
    const from = asked.current
    if (from === null || shown <= from) return
    asked.current = null
    // The table and the phone's list both have the row; only one is drawn.
    const row = [...document.querySelectorAll<HTMLElement>(`[data-row="${from}"]`)].find(
      (copy) => copy.getClientRects().length
    )
    row?.focus({ preventScroll: true })
  }, [shown])

  return href ? (
    <div className="flex">
      <Link
        href={href}
        scroll={false}
        onClick={() => {
          asked.current = shown
        }}
        className={ROW_ACTION}
      >
        {label ?? t('more')}
      </Link>
    </div>
  ) : null
}

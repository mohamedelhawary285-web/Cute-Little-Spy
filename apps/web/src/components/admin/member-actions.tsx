'use client'

import { useTranslations } from 'next-intl'
import { useEffect, useLayoutEffect, useRef } from 'react'

import { ACCOUNT_LINK } from '@/components/account/account-ui'
import { ProblemAlert } from '@/components/account/problem-alert'
import { Icon } from '@/components/ui/icon'
import { Link } from '@/i18n/navigation'
import type { MemberRow } from '@/lib/admin/members'
import { cn } from '@/lib/utils'

import { useMembersBoard, type MemberTarget } from './members-board'

/** The parts of the members page that answer a press. */

const ROW_ACTION = cn(ACCOUNT_LINK, 'gap-1.5 text-account-sm whitespace-nowrap')

/** What the last press did. The status is always there, so that it is read out. */
export function MembersNotice() {
  const t = useTranslations('Admin.members')
  const role = useTranslations('Account.roles')
  const { notice, noticeRef } = useMembersBoard()
  const problem = notice && 'refusal' in notice ? notice.refusal.problems[0] : undefined
  return (
    <div ref={noticeRef} tabIndex={-1} className="outline-none">
      <div role="status">
        {notice && 'done' in notice ? (
          <p className="mt-5 flex items-start gap-2 rounded-account-group bg-muted px-4 py-3.5 text-account-sm font-semibold lg:mt-7">
            <Icon name="done" className="mt-0.5 size-5" />
            <span>
              {'role' in notice
                ? t.rich('done.changed', {
                    person: () => <bdi>{notice.person}</bdi>,
                    role: role(notice.role)
                  })
                : t.rich('done.removed', {
                    person: () => <bdi>{notice.person}</bdi>
                  })}
            </span>
          </p>
        ) : null}
      </div>
      {notice && 'refusal' in notice && problem ? (
        <div className="mt-5 lg:mt-7">
          <ProblemAlert text={t(`problems.${problem}`)} />
        </div>
      ) : null}
    </div>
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

/** Changing a role and removing both ask first. Nothing is rendered without the right. */
export function MemberRowActions({ row }: { row: MemberRow }) {
  const t = useTranslations('Admin.members')
  const { openChange, openRemove, keepFocus } = useMembersBoard()
  const box = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const here = box.current
    // The row changed and these buttons go, one of them perhaps with the focus.
    return () => {
      if (here?.contains(document.activeElement)) keepFocus()
    }
  }, [keepFocus])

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

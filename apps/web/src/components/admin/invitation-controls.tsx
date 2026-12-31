'use client'

import { useTranslations } from 'next-intl'
import { useEffect, useOptimistic, useRef, useTransition } from 'react'

import { ACCOUNT_LINK, accountButton } from '@/components/account/account-ui'
import { Icon } from '@/components/ui/icon'
import { Link, useRouter } from '@/i18n/navigation'
import { invitationsHref, STATUSES, type InvitationStatus } from '@/lib/admin/invitations'
import { cn } from '@/lib/utils'

import { NoticeSlot, useKeptFocus } from './board-parts'
import { Address, useRefusalWords, type Target } from './invitation-words'
import { useBoard } from './invitations-board'

/** The parts of the invitations page that answer a press. */

const ROW_ACTION = cn(ACCOUNT_LINK, 'gap-1.5 text-account-sm whitespace-nowrap')

export function InviteButton({ className }: { className?: string }) {
  const t = useTranslations('Admin.invitations')
  const { openInvite } = useBoard()
  return (
    <button
      type="button"
      aria-haspopup="dialog"
      onClick={(event) => openInvite(event.currentTarget)}
      className={accountButton('primary', className)}
    >
      <Icon name="plus" className="size-5" />
      {t('invite')}
    </button>
  )
}

export function BoardNotice() {
  const t = useTranslations('Admin.invitations')
  const { notice, noticeRef, team } = useBoard()
  const words = useRefusalWords(team)
  const problem = notice && 'refusal' in notice ? notice.refusal.problems[0] : undefined
  return (
    <NoticeSlot
      ref={noticeRef}
      done={
        notice && 'done' in notice
          ? t.rich(notice.dropped ? 'done.againDropped' : `done.${notice.done}`, {
              address: () => <Address>{notice.email}</Address>,
              count: notice.dropped ?? 0
            })
          : null
      }
      problem={notice && 'refusal' in notice && problem ? words(problem, notice) : null}
    />
  )
}

/** The filter on a phone. It stands in the address, like the links of a wide page. */
export function FilterSelect({ status }: { status: InvitationStatus | null }) {
  const t = useTranslations('Admin.invitations')
  const router = useRouter()
  const [, start] = useTransition()
  const [shown, setShown] = useOptimistic(status)
  return (
    <label className="flex min-h-12.5 items-center justify-between gap-3 rounded-account-field border border-input px-4 has-focus-visible:outline-3 has-focus-visible:outline-offset-2 has-focus-visible:outline-muted-foreground md:hidden">
      <span className="text-muted-foreground">{t('show')}</span>
      <select
        value={shown ?? ''}
        onChange={(event) => {
          const next = STATUSES.find((known) => known === event.target.value) ?? null
          start(() => {
            setShown(next)
            router.push(invitationsHref(next), { scroll: false })
          })
        }}
        className="min-h-11 flex-1 cursor-pointer bg-background text-end text-foreground outline-none"
      >
        <option value="">{t('all')}</option>
        {STATUSES.map((known) => (
          <option key={known} value={known}>
            {t(`status.${known}`)}
          </option>
        ))}
      </select>
    </label>
  )
}

/** Sending again acts at once; revoking asks first. */
export function RowActions({
  target,
  canResend,
  canRevoke
}: {
  target: Target
  canResend: boolean
  canRevoke: boolean
}) {
  const t = useTranslations('Admin.invitations')
  const { sending, resend, openRevoke, keepFocus } = useBoard()
  const box = useKeptFocus<HTMLDivElement>(keepFocus)
  const busy = sending === target.id

  const named = (action: string) => t('actionFor', { action, address: target.email })
  const again = busy ? t('sending') : t('again')
  return (
    <div ref={box} className="flex flex-wrap gap-x-6 xl:gap-x-5">
      {canResend ? (
        <button
          type="button"
          aria-label={named(again)}
          aria-disabled={sending !== null || undefined}
          onClick={() => resend(target)}
          className={ROW_ACTION}
        >
          {busy ? <Icon name="busy" /> : null}
          {again}
        </button>
      ) : null}
      {canRevoke ? (
        <button
          type="button"
          aria-haspopup="dialog"
          aria-label={named(t('revoke'))}
          onClick={(event) => openRevoke(event.currentTarget, target)}
          className={ROW_ACTION}
        >
          {t('revoke')}
        </button>
      ) : null}
    </div>
  )
}

/**
 * Opens one more page of the list. The focus then goes to the first row that
 * came with it, because this link may be gone.
 */
export function ShowOlder({ href, shown }: { href: string | null; shown: number }) {
  const t = useTranslations('Admin.invitations')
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
        {t('older')}
      </Link>
    </div>
  ) : null
}

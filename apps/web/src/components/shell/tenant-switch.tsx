'use client'

import { useTranslations } from 'next-intl'
import { useCallback, useRef, useState, useTransition } from 'react'

import { ACCOUNT_TYPE } from '@/components/account/account-ui'
import { ProblemAlert } from '@/components/account/problem-alert'
import { AdminDialog, CloseCorner } from '@/components/admin/admin-dialog'
import { Icon } from '@/components/ui/icon'
import { isUsable, type Membership } from '@/lib/account/enter'
import type { SwitchState } from '@/lib/account/tenant'
import { asRole } from '@/lib/admin/access'
import { cn } from '@/lib/utils'

export type Teams = {
  /** Every team of the person; empty when they could not be read. */
  all: Membership[]
  /** The id of the team on screen. */
  current: string | null
  /** The Server Action, passed by the server layout like `signOut`. */
  switchTo?: (form: FormData) => Promise<SwitchState>
}

type Refused = { why: SwitchState['problem']; team: string }

export const teamName = (team: Membership | undefined) => team?.tenant_name ?? team?.tenant_slug

function NameAndRole({ name, role }: { name: string; role: string | undefined }) {
  const t = useTranslations('Account.roles')
  const known = asRole(role)
  return (
    <span className="flex min-w-0 flex-1 flex-col items-start text-start">
      <bdi className="max-w-full font-semibold wrap-anywhere">{name}</bdi>
      {known ? <span className="text-account-sm text-muted-foreground">{t(known)}</span> : null}
    </span>
  )
}

/**
 * The team on screen, always visible, and the way to another one (spec 002
 * T082; FR-039 to FR-041; design T079). With one team it is only its name.
 */
export function TeamSwitch({ all, current, switchTo, on }: Teams & { on: 'page' | 'panel' }) {
  const t = useTranslations('Shell')
  const dialog = useRef<HTMLDialogElement>(null)
  const [open, setOpen] = useState(false)
  const team = all.find((one) => one.tenant_id === current)
  const name = teamName(team) ?? t('team.unnamed')
  // Kept here and not in the dialog: closing it does not stop a switch.
  const [opening, setOpening] = useState<string | null>(null)
  const [refused, setRefused] = useState<Refused | null>(null)
  const [, start] = useTransition()
  const close = useCallback(() => {
    setOpen(false)
    setRefused(null)
  }, [])

  function choose(team: Membership) {
    if (opening || !switchTo) return
    setOpening(team.tenant_id)
    setRefused(null)
    const form = new FormData()
    form.set('to', team.tenant_id)
    start(async () => {
      let answer: SwitchState
      try {
        answer = await switchTo(form)
      } catch {
        answer = { problem: 'failed' }
      }
      if (answer.path) {
        // A whole page: nothing of the team before may stay (FR-041). Until it
        // is there, the row keeps saying that it opens.
        window.location.assign(answer.path)
        return
      }
      setRefused({ why: answer.problem ?? 'failed', team: teamName(team) ?? t('team.unnamed') })
      setOpening(null)
    })
  }

  return (
    <div className={ACCOUNT_TYPE}>
      {all.length > 1 && switchTo ? (
        <button
          type="button"
          aria-haspopup="dialog"
          onClick={() => setOpen(true)}
          className={cn(
            'flex min-h-15 w-full cursor-pointer items-center gap-3 rounded-account-field px-3 py-1.5 focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-muted-foreground',
            on === 'page' ? 'bg-muted' : 'bg-background'
          )}
        >
          <span className="sr-only">{t('team.switchFrom')}</span>
          <NameAndRole name={name} role={team?.role} />
          <Icon name="choose" className="size-5" />
        </button>
      ) : (
        <div className={cn('flex', on === 'page' ? 'py-1' : 'px-3')}>
          <NameAndRole name={name} role={team?.role} />
        </div>
      )}
      {/* Also open when only one team is left: it says what happened. */}
      {open && switchTo ? (
        <SwitchDialog
          ref={dialog}
          teams={all}
          current={current}
          name={name}
          opening={opening}
          refused={refused}
          choose={choose}
          onClose={close}
        />
      ) : null}
    </div>
  )
}

function SwitchDialog({
  ref,
  teams,
  current,
  name,
  opening,
  refused,
  choose,
  onClose
}: {
  ref: React.RefObject<HTMLDialogElement | null>
  teams: Membership[]
  current: string | null
  name: string
  opening: string | null
  refused: Refused | null
  choose: (team: Membership) => void
  onClose: () => void
}) {
  const t = useTranslations('Shell')
  const account = useTranslations('Account')
  const nameOf = (team: Membership) => teamName(team) ?? t('team.unnamed')

  return (
    <AdminDialog
      ref={ref}
      size="list"
      title={t('team.switch')}
      corner={<CloseCorner label={t('close')} onClose={() => ref.current?.close()} />}
      onClose={onClose}
    >
      {refused?.why ? (
        <ProblemAlert
          text={t.rich(`team.problems.${refused.why}`, {
            other: () => <bdi>{refused.team}</bdi>,
            team: () => <bdi>{name}</bdi>
          })}
        />
      ) : null}
      <ul className="overflow-hidden rounded-account-group bg-muted">
        {teams.map((team) => {
          const here = team.tenant_id === current
          const row = 'flex min-h-16 w-full items-center gap-3 px-4 py-2'
          const words = <NameAndRole name={nameOf(team)} role={team.role} />
          return (
            <li key={team.tenant_id} className="border-t border-background first:border-t-0">
              {here || !isUsable(team) ? (
                <div aria-current={here || undefined} className={row}>
                  {words}
                  {here ? (
                    <span className="flex items-center gap-1.5 text-account-sm font-semibold">
                      <Icon name="done" className="size-5" />
                      {t('team.here')}
                    </span>
                  ) : (
                    <span className="text-account-sm text-muted-foreground">
                      {account('suspended')}
                    </span>
                  )}
                </div>
              ) : (
                <button
                  type="button"
                  aria-disabled={opening !== null || undefined}
                  onClick={() => choose(team)}
                  className={cn(
                    row,
                    'cursor-pointer focus-visible:outline-3 focus-visible:-outline-offset-3 focus-visible:outline-foreground aria-disabled:cursor-wait'
                  )}
                >
                  {words}
                  {opening === team.tenant_id ? (
                    <span className="flex items-center gap-2 text-account-sm">
                      <Icon name="busy" className="size-5" />
                      {t('team.opening')}
                    </span>
                  ) : (
                    <Icon name="next" className="rtl:-scale-x-100" />
                  )}
                </button>
              )}
            </li>
          )
        })}
      </ul>
      <p className="text-account-sm text-muted-foreground">{t('team.unsaved')}</p>
    </AdminDialog>
  )
}

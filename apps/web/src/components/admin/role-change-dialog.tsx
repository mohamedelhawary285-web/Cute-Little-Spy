'use client'

import { useTranslations } from 'next-intl'
import { useEffect, useId, useRef, useState, type SyntheticEvent } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { ProblemAlert } from '@/components/account/problem-alert'
import { SubmitButton } from '@/components/account/submit-button'
import { useRouter } from '@/i18n/navigation'
import type { Role } from '@/lib/admin/access'
import { changeMemberRole } from '@/lib/admin/member-actions'
import { readRoleChange, refused, type Answer, type Refusal } from '@/lib/admin/members'
import { cn } from '@/lib/utils'

import { AdminDialog, DialogButtons } from './admin-dialog'
import type { MemberTarget, Notice, Team } from './members-board'

const RADIO =
  'size-5.5 shrink-0 cursor-pointer appearance-none rounded-full border-2 border-input bg-background checked:border-7 checked:border-primary focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-muted-foreground'
const BOX = 'rounded-account-field border border-input'

/**
 * Changes one member's role (spec 002 T072; FR-033). No role is chosen in
 * advance and the current one is not offered. A refusal with no role chosen
 * stays here, at the field; every other refusal closes the dialog, after the
 * list has been refreshed, and speaks as a notice on the page (T067 C2).
 */
export function RoleChangeDialog({
  team,
  target,
  onClose,
  onNotice
}: {
  team: Team
  target: MemberTarget
  onClose: () => void
  onNotice: (notice: Notice) => void
}) {
  const t = useTranslations('Admin.members')
  const role = useTranslations('Account.roles')
  const can = useTranslations('Admin.invitations.can')
  const router = useRouter()
  const id = useId()
  const dialog = useRef<HTMLDialogElement>(null)
  const fieldset = useRef<HTMLFieldSetElement>(null)
  const [pending, setPending] = useState(false)
  const [chosen, setChosen] = useState<Role | null>(null)
  const [last, setLast] = useState<Refusal | null>(null)

  const roleProblem = last?.problems.includes('role') ?? false
  const person = () => <bdi>{target.person}</bdi>
  const leavesFieldSupervisor =
    target.role === 'field_supervisor' && chosen !== null && chosen !== 'field_supervisor'
  const leavesOwner = target.role === 'owner' && chosen !== null && chosen !== 'owner'

  useEffect(() => {
    // The first field that is wrong, once its message is there to be read with it.
    if (roleProblem) fieldset.current?.focus()
  }, [roleProblem])

  async function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    const data = new FormData(event.currentTarget)
    data.set('tenant', team.id)
    data.set('id', target.id)
    data.set('from', target.role)
    const read = readRoleChange(data)
    if ('problems' in read) {
      setLast(read)
      return
    }
    setLast(null)
    setPending(true)
    const answer: Answer = await changeMemberRole(data).catch(() => refused('unknown'))
    setPending(false)
    if ('done' in answer) {
      // C2: demoting yourself to a role that cannot read this page leaves it.
      if (target.self && (read.body.role === 'viewer' || read.body.role === 'field_supervisor')) {
        router.replace('/app')
        return
      }
      onNotice({ done: 'changed', person: target.person, role: read.body.role })
      dialog.current?.close()
    } else if (answer.problems.includes('role')) {
      setLast(answer)
    } else {
      onNotice({ refusal: answer, person: target.person })
      dialog.current?.close()
    }
  }

  return (
    <AdminDialog
      ref={dialog}
      size="form"
      title={t('changeTitle')}
      subtitle={t.rich('changeFor', { person })}
      onClose={onClose}
    >
      <form onSubmit={send} noValidate className="flex flex-col gap-5.5">
        <p className="text-pretty">{t.rich('askText', { person })}</p>
        <div className="flex flex-col gap-4">
          <fieldset
            ref={fieldset}
            tabIndex={-1}
            aria-describedby={roleProblem ? `${id}-role` : undefined}
            className="min-w-0 outline-none"
          >
            <legend className="mb-2 font-semibold">{t('toRole')}</legend>
            <div
              className={cn(
                BOX,
                'divide-y divide-border',
                roleProblem && 'border-2 border-foreground'
              )}
            >
              {target.offeredRoles.map((name) => (
                <label
                  key={name}
                  className="group flex cursor-pointer items-center gap-3 px-4 py-2"
                >
                  <input
                    type="radio"
                    name="role"
                    value={name}
                    checked={chosen === name}
                    onChange={() => {
                      setChosen(name)
                      setLast(null)
                    }}
                    className={RADIO}
                  />
                  <span className="flex flex-col leading-snug rtl:leading-relaxed">
                    <span className="group-has-checked:font-semibold">{role(name)}</span>
                    <span className="text-account-sm text-muted-foreground">{can(name)}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
          {roleProblem ? <ProblemAlert id={`${id}-role`} text={t('problems.role')} /> : null}
        </div>

        {leavesFieldSupervisor ? (
          <p className="text-pretty">{t('assignmentsEnd', { count: target.assignmentCount })}</p>
        ) : null}
        {leavesOwner ? <p className="text-pretty">{t('ownerEffect')}</p> : null}

        <DialogButtons>
          <button
            type="button"
            onClick={() => dialog.current?.close()}
            className={accountButton('quiet')}
          >
            {t('cancel')}
          </button>
          <div>
            <SubmitButton pending={pending} label={t('changeConfirm')} working={t('changing')} />
          </div>
        </DialogButtons>
      </form>
    </AdminDialog>
  )
}

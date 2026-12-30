'use client'

import { useTranslations } from 'next-intl'
import { useEffect, useId, useRef, useState, type SyntheticEvent } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { ProblemAlert } from '@/components/account/problem-alert'
import { SubmitButton } from '@/components/account/submit-button'
import { transferOwnership } from '@/lib/admin/member-actions'
import { refused, type Answer, type Transfer } from '@/lib/admin/members'

import { AdminDialog, DialogButtons } from './admin-dialog'
import { SelectField } from './admin-fields'
import type { Notice, Team } from './members-board'

/**
 * Hands the team over to another member (spec 002 T088; FR-034). Nobody is
 * chosen in advance. What it does and who can undo it is said once a member is
 * chosen, because it names them. As with a role change, a refusal closes the
 * dialog and speaks on the page, whose list is up to date by then.
 */
export function TransferDialog({
  team,
  transfer,
  onClose,
  onNotice
}: {
  team: Team
  transfer: Transfer
  onClose: () => void
  onNotice: (notice: Notice) => void
}) {
  const t = useTranslations('Admin.members')
  const id = useId()
  const dialog = useRef<HTMLDialogElement>(null)
  const form = useRef<HTMLFormElement>(null)
  const [pending, setPending] = useState(false)
  const [chosen, setChosen] = useState('')
  const [missing, setMissing] = useState(false)
  const next = transfer.people.find((one) => one.id === chosen)
  const person = () => <bdi>{next?.person}</bdi>

  useEffect(() => {
    // Once the message is there to be read with it.
    if (missing) form.current?.querySelector('select')?.focus()
  }, [missing])

  async function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    if (!next) {
      setMissing(true)
      return
    }
    setPending(true)
    const data = new FormData()
    data.set('tenant', team.id)
    data.set('id', next.id)
    const answer: Answer = await transferOwnership(data).catch(() => refused('unknownTransfer'))
    onNotice(
      'done' in answer
        ? { done: 'transferred', person: next.person }
        : { refusal: answer, person: next.person }
    )
    dialog.current?.close()
  }

  return (
    <AdminDialog
      ref={dialog}
      size="form"
      title={t('transfer')}
      subtitle={team.name ? t.rich('transferOf', { team: () => <bdi>{team.name}</bdi> }) : null}
      onClose={onClose}
    >
      <form ref={form} onSubmit={send} noValidate className="flex flex-col gap-5.5">
        <div className="flex flex-col gap-4">
          <SelectField
            label={t('newOwner')}
            name="id"
            value={chosen}
            invalid={missing}
            describedBy={missing ? `${id}-missing` : undefined}
            onPick={(value) => {
              setChosen(value)
              setMissing(false)
            }}
          >
            <option value="" disabled>
              {t('chooseMember')}
            </option>
            {transfer.people.map((one) => (
              <option key={one.id} value={one.id}>
                {one.label}
              </option>
            ))}
          </SelectField>
          {missing ? <ProblemAlert id={`${id}-missing`} text={t('problems.newOwner')} /> : null}
          <div aria-live="polite" className="flex flex-col gap-3 empty:hidden">
            {next ? (
              <>
                <p className="text-pretty">{t.rich('transferEffect', { person })}</p>
                {next.assignmentsEnd === null ? null : (
                  <p className="text-pretty">
                    {t('assignmentsEnd', { count: next.assignmentsEnd })}
                  </p>
                )}
                <p className="text-pretty">
                  {t.rich(transfer.otherOwner ? 'transferUndoOther' : 'transferUndo', { person })}
                </p>
                <p className="text-pretty">{t('transferEmails')}</p>
              </>
            ) : null}
          </div>
        </div>
        <DialogButtons>
          <button
            type="button"
            onClick={() => dialog.current?.close()}
            className={accountButton('quiet')}
          >
            {t('cancel')}
          </button>
          <div>
            <SubmitButton pending={pending} label={t('transfer')} working={t('transferring')} />
          </div>
        </DialogButtons>
      </form>
    </AdminDialog>
  )
}

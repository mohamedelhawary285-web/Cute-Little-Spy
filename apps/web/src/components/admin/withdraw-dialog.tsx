'use client'

import { useTranslations } from 'next-intl'
import { useRef, useState } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { SubmitButton } from '@/components/account/submit-button'
import { withdrawRegion } from '@/lib/admin/assignment-actions'
import { refused, type Answer, type Held } from '@/lib/admin/assignments'

import { AdminDialog, DialogButtons } from './admin-dialog'
import { usePersonName, type Notice, type Team } from './assignments-board'

/** Asks first: the person loses the region at their next action (spec 002 T077). */
export function WithdrawDialog({
  team,
  held,
  onClose,
  onNotice
}: {
  team: Team
  held: Held
  onClose: () => void
  onNotice: (notice: Notice) => void
}) {
  const t = useTranslations('Admin.assignments')
  const person = usePersonName()(held.person)
  const dialog = useRef<HTMLDialogElement>(null)
  const [pending, setPending] = useState(false)

  async function send() {
    if (pending) return
    setPending(true)
    const form = new FormData()
    form.set('tenant', team.id)
    form.set('id', held.id)
    const answer: Answer = await withdrawRegion(form).catch(() => refused('unknownWithdraw'))
    // Whatever happened, the list behind the question now shows it.
    onNotice(
      'done' in answer
        ? { done: 'withdrawn', person, region: held.region }
        : { problem: answer.problems[0] ?? 'failed', person }
    )
    dialog.current?.close()
  }

  return (
    <AdminDialog
      ref={dialog}
      size="question"
      title={t.rich('withdrawTitle', { region: () => <bdi>{held.region}</bdi> })}
      onClose={onClose}
    >
      <p className="text-pretty">{t.rich('withdrawText', { person: () => <bdi>{person}</bdi> })}</p>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          void send()
        }}
      >
        <DialogButtons>
          <button
            type="button"
            onClick={() => dialog.current?.close()}
            className={accountButton('quiet')}
          >
            {t('keep')}
          </button>
          <div>
            <SubmitButton
              pending={pending}
              label={t('confirmWithdraw')}
              working={t('withdrawing')}
            />
          </div>
        </DialogButtons>
      </form>
    </AdminDialog>
  )
}

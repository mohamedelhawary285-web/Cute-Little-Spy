'use client'

import { useTranslations } from 'next-intl'
import { useRef, useState } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { SubmitButton } from '@/components/account/submit-button'
import { revoke } from '@/lib/admin/invitation-actions'
import { refused, type Answer } from '@/lib/admin/invitations'

import { AdminDialog, DialogButtons } from './admin-dialog'
import { Address } from './invitation-words'
import type { Notice, Target, Team } from './invitations-board'

/** Asks first, because the link stops working at once (spec 002 T035). */
export function RevokeDialog({
  team,
  target,
  onClose,
  onNotice
}: {
  team: Team
  target: Target
  onClose: () => void
  onNotice: (notice: Notice) => void
}) {
  const t = useTranslations('Admin.invitations')
  const dialog = useRef<HTMLDialogElement>(null)
  const [pending, setPending] = useState(false)

  async function send() {
    if (pending) return
    setPending(true)
    const form = new FormData()
    form.set('tenant', team.id)
    form.set('id', target.id)
    const answer: Answer = await revoke(form).catch(() => refused('unknown'))
    // Whatever happened, the list behind the question now shows it.
    onNotice(
      'done' in answer
        ? { done: 'revoked', email: target.email }
        : { refusal: answer, email: target.email, revoking: true }
    )
    dialog.current?.close()
  }

  return (
    <AdminDialog ref={dialog} size="question" title={t('ask')} onClose={onClose}>
      <p className="text-pretty">
        {t.rich('askText', { address: () => <Address>{target.email}</Address> })}
      </p>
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
            <SubmitButton pending={pending} label={t('confirm')} />
          </div>
        </DialogButtons>
      </form>
    </AdminDialog>
  )
}

'use client'

import { useTranslations } from 'next-intl'
import { useRef, useState } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { SubmitButton } from '@/components/account/submit-button'
import { useRouter } from '@/i18n/navigation'
import { removeMember } from '@/lib/admin/member-actions'
import { refused, type Answer } from '@/lib/admin/members'

import { AdminDialog, DialogButtons } from './admin-dialog'
import type { MemberTarget, Notice, Team } from './members-board'

/** Asks first, because the member loses access at once (spec 002 T072). */
export function RemoveMemberDialog({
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
  const router = useRouter()
  const dialog = useRef<HTMLDialogElement>(null)
  const [pending, setPending] = useState(false)
  const person = () => <bdi>{target.person}</bdi>

  async function send() {
    if (pending) return
    setPending(true)
    const form = new FormData()
    form.set('tenant', team.id)
    form.set('id', target.id)
    form.set('from', target.role)
    const answer: Answer = await removeMember(form).catch(() => refused('unknownRemove'))
    // Whatever happened, the list behind the question now shows it.
    if ('done' in answer && target.self) {
      // C2: removing yourself lands where a person with no team lands.
      router.replace('/enter')
      return
    }
    onNotice(
      'done' in answer
        ? { done: 'removed', person: target.person }
        : { refusal: answer, person: target.person }
    )
    dialog.current?.close()
  }

  return (
    <AdminDialog ref={dialog} size="question" title={t('removeTitle')} onClose={onClose}>
      <div className="flex flex-col gap-3">
        <p className="text-pretty">{t.rich('removeText', { person })}</p>
        {target.self ? <p className="text-pretty">{t('removeSelf')}</p> : null}
      </div>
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
            <SubmitButton pending={pending} label={t('confirmRemove')} working={t('removing')} />
          </div>
        </DialogButtons>
      </form>
    </AdminDialog>
  )
}

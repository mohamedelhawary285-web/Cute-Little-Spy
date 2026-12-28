'use client'

import { useTranslations } from 'next-intl'
import { useRef, useState } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { SubmitButton } from '@/components/account/submit-button'
import { deleteRegion } from '@/lib/admin/region-actions'
import type { RegionRow } from '@/lib/admin/region-tree'
import { refused, type Answer } from '@/lib/admin/regions'

import { AdminDialog, DialogButtons } from './admin-dialog'
import type { Notice, Team } from './regions-board'

/** Asks first: a deleted region does not come back (spec 002 T076). */
export function DeleteRegionDialog({
  team,
  region,
  onClose,
  onNotice
}: {
  team: Team
  region: RegionRow
  onClose: () => void
  onNotice: (notice: Notice) => void
}) {
  const t = useTranslations('Admin.regions')
  const dialog = useRef<HTMLDialogElement>(null)
  const [pending, setPending] = useState(false)

  async function send() {
    if (pending) return
    setPending(true)
    const form = new FormData()
    form.set('tenant', team.id)
    form.set('id', region.id)
    const answer: Answer = await deleteRegion(form).catch(() => refused('unknownDelete'))
    // Whatever happened, the tree behind the question now shows it.
    onNotice(
      'done' in answer
        ? { done: 'deleted', region: region.name }
        : { problem: answer.problems[0] ?? 'failed', region: region.name }
    )
    dialog.current?.close()
  }

  return (
    <AdminDialog
      ref={dialog}
      size="question"
      title={t.rich('deleteTitle', { region: () => <bdi>{region.name}</bdi> })}
      onClose={onClose}
    >
      <p className="text-pretty">{t('deleteText')}</p>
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
            <SubmitButton pending={pending} label={t('confirmDelete')} working={t('deleting')} />
          </div>
        </DialogButtons>
      </form>
    </AdminDialog>
  )
}

'use client'

import { useTranslations } from 'next-intl'
import { useEffect, useId, useRef, useState, type SyntheticEvent } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { ProblemAlert } from '@/components/account/problem-alert'
import { SubmitButton } from '@/components/account/submit-button'
import { assignRegion } from '@/lib/admin/assignment-actions'
import {
  readAssignment,
  refused,
  type Answer,
  type Person,
  type Problem
} from '@/lib/admin/assignments'
import { ancestorsOf, type RegionRow } from '@/lib/admin/region-tree'
import { cn } from '@/lib/utils'

import { AdminDialog, BOX, CloseCorner, DialogButtons, RADIO } from './admin-dialog'
import { NameList } from './admin-fields'
import { useAssignmentWords, usePersonName, type Notice, type Team } from './assignments-board'
import { RegionChoice } from './region-choice'

/** What the page says instead: after these there is nothing left to correct here. */
const FOR_THE_PAGE: readonly Problem[] = ['role', 'already']

/**
 * Assigns one region to one person (spec 002 T077; FR-036, D77). There is no
 * store to choose (FR-038).
 */
export function AssignDialog({
  team,
  rows,
  person,
  onClose,
  onNotice
}: {
  team: Team
  rows: RegionRow[]
  person: Person
  onClose: () => void
  onNotice: (notice: Notice) => void
}) {
  const t = useTranslations('Admin.assignments')
  const words = useAssignmentWords()
  const name = usePersonName()(person.name ?? person.email)
  const id = useId()
  const dialog = useRef<HTMLDialogElement>(null)
  const fieldset = useRef<HTMLFieldSetElement>(null)
  const [pending, setPending] = useState(false)
  const [chosenId, setChosenId] = useState<string | null>(null)
  const [last, setLast] = useState<Problem | null>(null)

  const held = new Set(person.held.map((one) => one.regionId))
  // Somebody may delete the region, or assign it, while this is open.
  const chosen = rows.find((row) => row.id === chosenId && !held.has(row.id)) ?? null
  const below = chosen ? rows.filter((row) => row.parentId === chosen.id) : []
  const regionProblem = last === 'region' || last === 'regionGone' ? last : null

  useEffect(() => {
    // Once its message is there to be read with it.
    if (regionProblem) fieldset.current?.focus()
  }, [regionProblem])

  async function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    const data = new FormData(event.currentTarget)
    data.set('tenant', team.id)
    data.set('user_id', person.id)
    data.set('region_id', chosen?.id ?? '')
    const read = readAssignment(data)
    if ('problems' in read) {
      setLast(read.problems[0] ?? 'failed')
      return
    }
    setLast(null)
    setPending(true)
    const answer: Answer = await assignRegion(data).catch(() => refused('unknown'))
    setPending(false)
    if ('done' in answer) {
      onNotice({ done: 'assigned', person: name, region: chosen?.name ?? '' })
      dialog.current?.close()
      return
    }
    const problem = answer.problems[0] ?? 'failed'
    if (dialog.current?.open && !FOR_THE_PAGE.includes(problem)) setLast(problem)
    else {
      onNotice({ problem, person: name })
      dialog.current?.close()
    }
  }

  return (
    <AdminDialog
      ref={dialog}
      size="form"
      title={t('assign')}
      subtitle={t.rich('assignTo', { person: () => <bdi>{name}</bdi> })}
      onClose={onClose}
      corner={<CloseCorner label={t('close')} onClose={() => dialog.current?.close()} />}
    >
      <form onSubmit={send} noValidate className="flex flex-col gap-5.5">
        <div className="flex flex-col gap-3">
          <fieldset
            ref={fieldset}
            tabIndex={-1}
            aria-describedby={regionProblem ? `${id}-region` : undefined}
            className="min-w-0 outline-none"
          >
            <legend className="mb-2 font-semibold">{t('region')}</legend>
            <RegionChoice
              rows={rows}
              find={t('find')}
              noMatch={(search) => t('noMatch', { search })}
              isChosen={(row) => row.id === chosen?.id}
              invalid={regionProblem !== null}
            >
              {(row) =>
                held.has(row.id) ? (
                  <>
                    <bdi className="min-w-0 ps-8.5 wrap-anywhere">{row.name}</bdi>
                    <span className="text-account-sm text-muted-foreground">{t('assigned')}</span>
                  </>
                ) : (
                  <label className="flex min-h-11 min-w-0 flex-1 cursor-pointer items-center gap-3">
                    <input
                      type="radio"
                      name="region_id"
                      value={row.id}
                      checked={row.id === chosen?.id}
                      onChange={() => {
                        setChosenId(row.id)
                        setLast(null)
                      }}
                      className={cn(RADIO, 'peer')}
                    />
                    <bdi className="min-w-0 flex-1 wrap-anywhere peer-checked:font-semibold">
                      {row.name}
                    </bdi>
                    {ancestorsOf(rows, row.id).some((above) => held.has(above.id)) ? (
                      <span className="text-account-sm text-muted-foreground">{t('included')}</span>
                    ) : null}
                  </label>
                )
              }
            </RegionChoice>
          </fieldset>
          {regionProblem ? (
            <ProblemAlert id={`${id}-region`} text={words(regionProblem, name)} />
          ) : null}
          <p role="status" className="text-account-sm text-pretty text-muted-foreground">
            {chosen
              ? below.length
                ? t.rich('includes', {
                    regions: () => <NameList names={below.map((row) => row.name)} />
                  })
                : t('includesLater')
              : null}
          </p>
        </div>

        <fieldset className="min-w-0">
          <legend className="mb-2 font-semibold">{t('what')}</legend>
          <div className={cn(BOX, 'divide-y divide-border')}>
            {(['submit', 'view'] as const).map((may) => (
              <label key={may} className="group flex cursor-pointer items-center gap-3 px-4 py-2">
                <input
                  type="radio"
                  name="can_submit"
                  value={may === 'submit' ? 'yes' : 'no'}
                  defaultChecked={may === 'submit'}
                  className={RADIO}
                />
                <span className="flex flex-col leading-snug rtl:leading-relaxed">
                  <span className="group-has-checked:font-semibold">{t(may)}</span>
                  <span className="text-account-sm text-muted-foreground"> {t(`${may}Text`)}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        {last && !regionProblem ? <ProblemAlert text={words(last, name)} /> : null}
        <DialogButtons>
          <button
            type="button"
            onClick={() => dialog.current?.close()}
            className={accountButton('quiet')}
          >
            {t('cancel')}
          </button>
          <div>
            <SubmitButton pending={pending} label={t('confirmAssign')} working={t('assigning')} />
          </div>
        </DialogButtons>
      </form>
    </AdminDialog>
  )
}

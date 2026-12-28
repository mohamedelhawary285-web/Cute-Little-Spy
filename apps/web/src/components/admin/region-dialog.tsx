'use client'

import { useLocale, useTranslations } from 'next-intl'
import { useEffect, useId, useRef, useState, type SyntheticEvent } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { ProblemAlert } from '@/components/account/problem-alert'
import { SubmitButton } from '@/components/account/submit-button'
import { saveRegion } from '@/lib/admin/region-actions'
import { coverageChange, descendantsOf, type RegionRow } from '@/lib/admin/region-tree'
import { LONGEST_NAME, readRegion, refused, type Answer, type Problem } from '@/lib/admin/regions'
import { COUNTRIES } from '@/lib/records/types'

import { AdminDialog, CloseCorner, DialogButtons } from './admin-dialog'
import { NameList, SelectField, TextField } from './admin-fields'
import { useRegionWords, type Notice, type Team } from './regions-board'

const NAMES: readonly Problem[] = ['nameEn', 'nameAr']
const PLACES: readonly Problem[] = ['depth', 'cycle', 'parentGone']
const namesOf = (rows: RegionRow[]) => rows.map((row) => row.name)

/**
 * Adds a region, or changes one (spec 002 T076; FR-035). Only what was changed
 * is sent. Moving says first who will cover the region and who will not.
 */
export function RegionDialog({
  team,
  rows,
  region,
  startIn,
  onClose,
  onNotice
}: {
  team: Team
  rows: RegionRow[]
  /** The one to change, or null to add one. */
  region: RegionRow | null
  startIn: string | null
  onClose: () => void
  onNotice: (notice: Notice) => void
}) {
  const t = useTranslations('Admin.regions')
  const words = useRegionWords()
  const locale = useLocale()
  const id = useId()
  const dialog = useRef<HTMLDialogElement>(null)
  const form = useRef<HTMLFormElement>(null)
  const [pending, setPending] = useState(false)
  const [parentId, setParentId] = useState(startIn)
  const [picked, setPicked] = useState<string | null>(region?.country ?? null)
  const [last, setLast] = useState<{ problems: Problem[]; nameEn: string } | null>(null)

  // Somebody may delete the place while this is open.
  const parent = rows.find((row) => row.id === parentId) ?? null
  const start = rows.find((row) => row.id === startIn)
  const country = picked ?? parent?.country ?? team.country
  const countries = new Intl.DisplayNames([locale], { type: 'region' })
  const below = region ? new Set(descendantsOf(rows, region.id).map((row) => row.id)) : null
  const places = rows.filter((row) => row.id !== region?.id && !below?.has(row.id))
  const change = region ? coverageChange(rows, region.id, parent?.id ?? null) : null

  const problems = last?.problems ?? []
  const nameProblem = problems.find((problem) => NAMES.includes(problem))
  const taken = problems.includes('taken')
  const placeProblem = problems.find((problem) => PLACES.includes(problem))
  const formProblem = problems.find(
    (problem) => problem !== 'taken' && !NAMES.includes(problem) && !PLACES.includes(problem)
  )

  useEffect(() => {
    form.current?.querySelector<HTMLElement>('[name="name_en"]')?.focus()
  }, [])
  useEffect(() => {
    // The first field that is wrong, once its message is there to be read with it.
    if (last) form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
  }, [last])

  const forget = (gone: readonly Problem[]) =>
    setLast((before) => {
      if (!before?.problems.some((problem) => gone.includes(problem))) return before
      const left = before.problems.filter((problem) => !gone.includes(problem))
      return left.length ? { ...before, problems: left } : null
    })

  function doneNotice(names: { en: string; ar: string }): Notice {
    const name = locale === 'ar' ? names.ar : names.en
    const inside = { region: name, parent: parent?.name }
    if (!region) return { done: parent ? 'addedInside' : 'added', ...inside }
    if ((parent?.id ?? null) === region.parentId) return { done: 'saved', region: name }
    return { done: parent ? 'moved' : 'movedTop', ...inside }
  }

  async function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    const data = new FormData(event.currentTarget)
    const typed = (name: string) => String(data.get(name) ?? '').trim()
    const names = { en: typed('name_en'), ar: typed('name_ar') }
    if (region) {
      const before = {
        name_en: region.nameEn,
        name_ar: region.nameAr,
        parent_region_id: region.parentId ?? '',
        country: region.country
      }
      for (const [field, value] of Object.entries(before)) {
        if (typed(field) === value) data.delete(field)
      }
      if (![...data.keys()].some((field) => field in before)) {
        dialog.current?.close()
        return
      }
      data.set('id', region.id)
    }
    data.set('tenant', team.id)
    const read = readRegion(data)
    if ('problems' in read) {
      setLast({ problems: read.problems, nameEn: names.en })
      return
    }
    setLast(null)
    setPending(true)
    const answer: Answer = await saveRegion(data).catch(() => refused('unknown'))
    setPending(false)
    if ('done' in answer) {
      onNotice(doneNotice(names))
      dialog.current?.close()
    } else if (dialog.current?.open && !answer.problems.includes('gone')) {
      setLast({ problems: answer.problems, nameEn: names.en })
    } else {
      // It is gone, or this was closed while it was being sent: the page says it.
      onNotice({ problem: answer.problems[0] ?? 'failed', region: names.en })
      dialog.current?.close()
    }
  }

  const field = (name: 'en' | 'ar', problem: 'nameEn' | 'nameAr') => {
    const wrong = problems.includes(problem) || (name === 'en' && taken)
    return (
      <TextField
        label={t(problem)}
        name={`name_${name}`}
        language={name}
        maxLength={LONGEST_NAME}
        defaultValue={region?.[problem]}
        invalid={wrong}
        describedBy={wrong ? `${id}-name` : undefined}
        onEdit={() => forget([problem, 'taken'])}
      />
    )
  }

  return (
    <AdminDialog
      ref={dialog}
      size="form"
      title={region ? t('editTitle') : t('addTitle')}
      subtitle={
        region ? (
          <bdi>{region.name}</bdi>
        ) : start ? (
          t.rich('addBelow', { region: () => <bdi>{start.name}</bdi> })
        ) : null
      }
      onClose={onClose}
      corner={<CloseCorner label={t('close')} onClose={() => dialog.current?.close()} />}
    >
      <form ref={form} onSubmit={send} noValidate className="flex flex-col gap-5.5">
        <div className="flex flex-col gap-4">
          {field('en', 'nameEn')}
          {field('ar', 'nameAr')}
          {last && (nameProblem || taken) ? (
            <ProblemAlert id={`${id}-name`} text={words(nameProblem ?? 'taken', last.nameEn)} />
          ) : null}
          <SelectField
            label={t('inside')}
            name="parent_region_id"
            value={parent?.id ?? ''}
            invalid={Boolean(placeProblem)}
            describedBy={placeProblem ? `${id}-place` : undefined}
            onPick={(value) => {
              setParentId(value || null)
              forget(PLACES)
            }}
          >
            <option value="">{t('top')}</option>
            {places.map((row) => (
              <option key={row.id} value={row.id}>
                {row.name}
              </option>
            ))}
          </SelectField>
          {placeProblem ? <ProblemAlert id={`${id}-place`} text={words(placeProblem, '')} /> : null}
          <div role="status" className="empty:hidden">
            {region && change && (change.gained.length || change.lost.length) ? (
              <ProblemAlert
                quiet
                text={t.rich(
                  !change.lost.length
                    ? 'moveGained'
                    : !change.gained.length
                      ? 'moveLost'
                      : 'moveBoth',
                  {
                    region: () => <bdi>{region.name}</bdi>,
                    gained: () => <NameList names={namesOf(change.gained)} />,
                    lost: () => <NameList names={namesOf(change.lost)} />
                  }
                )}
              />
            ) : null}
          </div>
          <SelectField label={t('country')} name="country" value={country} onPick={setPicked}>
            {[...new Set([country, team.country, ...COUNTRIES])].map((code) => (
              <option key={code} value={code}>
                {countries.of(code) ?? code}
              </option>
            ))}
          </SelectField>
        </div>
        {formProblem ? <ProblemAlert text={words(formProblem, '')} /> : null}
        <DialogButtons>
          <button
            type="button"
            onClick={() => dialog.current?.close()}
            className={accountButton('quiet')}
          >
            {t('cancel')}
          </button>
          <div>
            <SubmitButton
              pending={pending}
              label={region ? t('save') : t('add')}
              working={region ? t('saving') : t('adding')}
            />
          </div>
        </DialogButtons>
      </form>
    </AdminDialog>
  )
}

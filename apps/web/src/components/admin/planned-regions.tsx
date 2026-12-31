'use client'

import { useTranslations } from 'next-intl'
import { Suspense, use, useId, type ReactNode } from 'react'

import { ProblemAlert } from '@/components/account/problem-alert'
import { ancestorsOf, descendantsOf, type RegionRow } from '@/lib/admin/region-tree'

import { CHECKBOX } from './admin-dialog'
import { RegionChoice } from './region-choice'

/** Each chosen region, and whether the person may send records in there. */
export type Chosen = ReadonlyMap<string, boolean>

type Props = {
  /** Null when they did not load. */
  regions: Promise<RegionRow[] | null>
  chosen: Chosen
  onChange: (chosen: Chosen) => void
  problem: string | null
}

/** The regions a Field Supervisor starts with (spec 002 T078; FR-018). */
export function PlannedRegions(props: Props) {
  const t = useTranslations('Admin.invitations.regions')
  const id = useId()
  return (
    <div className="flex flex-col gap-4">
      <fieldset
        aria-describedby={props.problem ? `${id}-regions ${id}-hint` : `${id}-hint`}
        className="min-w-0"
      >
        <legend className="mb-2 font-semibold">{t('legend')}</legend>
        <Suspense fallback={<Hint id={`${id}-hint`}>{t('loading')}</Hint>}>
          <Choice {...props} hintId={`${id}-hint`} />
        </Suspense>
      </fieldset>
      {props.problem ? <ProblemAlert id={`${id}-regions`} text={props.problem} /> : null}
    </div>
  )
}

const Hint = ({ id, children }: { id: string; children: ReactNode }) => (
  <p id={id} className="text-account-sm text-pretty text-muted-foreground">
    {children}
  </p>
)

function Choice({ regions, chosen, onChange, problem, hintId }: Props & { hintId: string }) {
  const t = useTranslations('Admin.invitations.regions')
  const rows = use(regions)
  if (!rows) return <Hint id={hintId}>{t('broken')}</Hint>
  if (!rows.length) return <Hint id={hintId}>{t('none')}</Hint>

  // Somebody may delete a chosen region while this is open.
  const known = rows.filter((row) => chosen.has(row.id))
  const toggle = (row: RegionRow, on: boolean) => {
    const next = new Map(known.map(({ id }) => [id, chosen.get(id)!]))
    if (on) {
      // What is below comes with it, so it is not chosen on its own any more.
      for (const below of descendantsOf(rows, row.id)) next.delete(below.id)
      next.set(row.id, true)
    } else next.delete(row.id)
    onChange(next)
  }

  return (
    <div className="flex flex-col gap-3">
      <Hint id={hintId}>{t('hint')}</Hint>
      <input
        type="hidden"
        name="regions"
        value={JSON.stringify(
          known.map(({ id }) => ({ region_id: id, can_submit: chosen.get(id) }))
        )}
      />
      <RegionChoice
        rows={rows}
        find={t('find')}
        noMatch={(search) => t('noMatch', { search })}
        isChosen={(row) => chosen.has(row.id)}
        invalid={Boolean(problem)}
      >
        {(row) => {
          const may = chosen.get(row.id)
          if (ancestorsOf(rows, row.id).some(({ id }) => chosen.has(id))) {
            return (
              <>
                <bdi>{row.name}</bdi>
                <span className="text-account-sm text-muted-foreground">{t('included')}</span>
              </>
            )
          }
          return (
            <>
              <label className="flex min-h-11 min-w-0 flex-1 cursor-pointer items-center gap-3 has-checked:font-semibold">
                <input
                  type="checkbox"
                  checked={may !== undefined}
                  onChange={(event) => toggle(row, event.target.checked)}
                  className={CHECKBOX}
                />
                <bdi className="min-w-0 wrap-anywhere">{row.name}</bdi>
              </label>
              {may === undefined ? null : (
                <select
                  aria-label={t('canDo', { region: row.name })}
                  value={may ? 'yes' : 'no'}
                  onChange={(event) =>
                    onChange(new Map(chosen).set(row.id, event.target.value === 'yes'))
                  }
                  className="min-h-11 cursor-pointer rounded-md bg-background px-1 text-account-sm text-foreground underline underline-offset-4 focus-visible:outline-3 focus-visible:outline-muted-foreground"
                >
                  <option value="yes">{t('submit')}</option>
                  <option value="no">{t('view')}</option>
                </select>
              )}
            </>
          )
        }}
      </RegionChoice>
    </div>
  )
}

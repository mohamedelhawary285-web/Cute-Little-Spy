'use client'

import { useLocale, useTranslations } from 'next-intl'
import { useState } from 'react'

import { BranchMap, type NumberedPoint } from '@/components/map/branch-map'
import type { MapPoint } from '@/components/map/points'
import { buttonClass } from '@/components/ui/button'
import { Icon } from '@/components/ui/icon'
import { useRouter } from '@/i18n/navigation'
import { saveBranch } from '@/lib/records/actions'
import type { Region, SaveState } from '@/lib/records/types'

import { Field, FormDialog } from './form-dialog'
import { PicturePicker } from './picture-upload'
import { forget, sendPictures, undescribed, type PictureDraft } from './pictures'

type EditableBranch = {
  id: string
  name: string
  address: string | null
  regionId: string | null
  lat: number | null
  lng: number | null
  approved: boolean
}

type Point = { lat: number; lng: number }

/** Adds a branch to a company, or changes the one it is given (FR-068). */
export function BranchForm({
  company,
  branch,
  regions,
  canAddRegion,
  around,
  today
}: {
  company: { id: string; name: string; isOwn: boolean }
  branch?: EditableBranch
  regions: ReadonlyArray<Region>
  /** Owner or Admin: may name the first region. */
  canAddRegion: boolean
  /** The branches already on the map, to place this one among them. */
  around: {
    branches: ReadonlyArray<NumberedPoint>
    own: ReadonlyArray<MapPoint & { name: string }>
    tiles: string | null
  }
  today: string
}) {
  const t = useTranslations('Records')
  const locale = useLocale()
  const router = useRouter()
  const start: Point | null =
    branch?.lat != null && branch.lng != null ? { lat: branch.lat, lng: branch.lng } : null
  const [point, setPoint] = useState(start)
  const [drafts, setDrafts] = useState<PictureDraft[]>([])
  // Set once the branch is saved and only some pictures are left to add.
  const [added, setAdded] = useState<{ id: string; sent: boolean } | null>(null)
  const unplaced = branch && !start
  const fieldError = (name: string, errors: Record<string, string>) =>
    errors[name] ? t(`fieldErrors.${name}.${errors[name]}`) : undefined

  async function save(form: FormData): Promise<SaveState> {
    const marked = undescribed(drafts)
    if (marked) {
      setDrafts(marked)
      return { status: 'error', fields: {}, code: 'describe' }
    }
    let made = added
    if (!made) {
      const answer = await saveBranch(form)
      if (answer.status === 'error' || !drafts.length || !answer.id) return answer
      made = { id: answer.id, sent: answer.sent }
    }
    const { refused, sent } = await sendPictures(
      drafts,
      { location_id: made.id },
      locale,
      String(form.get('tenant') ?? '')
    )
    setDrafts(refused)
    router.refresh()
    if (refused.length) {
      setAdded(made)
      return { status: 'error', fields: {}, code: 'branchPicturesLeft' }
    }
    return { status: 'saved', sent: made.sent && sent }
  }

  return (
    <FormDialog
      look={branch && !unplaced ? 'outline' : 'primary'}
      trigger={
        unplaced ? (
          <>
            <Icon name="pin" />
            <span>
              {t('branch.setLocation')} <span className="sr-only">{branch.name}</span>
            </span>
          </>
        ) : branch ? (
          t('branch.edit')
        ) : (
          <>
            <Icon name="plus" />
            {t('branch.add')}
          </>
        )
      }
      title={t(unplaced ? 'branch.setLocation' : branch ? 'branch.edit' : 'branch.add')}
      subtitle={branch ? branch.name : company.name}
      submit={t(added ? 'pictures.save' : 'branch.save')}
      savedText={(sent) => t(sent ? 'branch.saved' : 'branch.savedNotSent')}
      action={save}
      onOpen={() => {
        forget(drafts)
        setDrafts([])
        setAdded(null)
        setPoint(start)
      }}
    >
      {(errors) =>
        added ? (
          <PicturePicker drafts={drafts} onChange={setDrafts} today={today} />
        ) : (
          <>
            {branch ? (
              <input type="hidden" name="id" value={branch.id} />
            ) : (
              <input type="hidden" name="company_id" value={company.id} />
            )}
            <Field
              name="name"
              label={t('branch.name')}
              dir="auto"
              maxLength={500}
              defaultValue={branch?.name}
              error={fieldError('name', errors)}
            />
            <Field
              name="address"
              label={t('branch.address')}
              optional
              dir="auto"
              maxLength={500}
              defaultValue={branch?.address ?? undefined}
              error={fieldError('address', errors)}
            />
            {regions.length ? (
              <Field
                name="region_id"
                label={t('branch.region')}
                defaultValue={branch?.regionId ?? (regions.length === 1 ? regions[0]!.id : '')}
                options={[
                  { value: '', label: t('branch.chooseRegion') },
                  ...regions.map((r) => ({ value: r.id, label: r.name }))
                ]}
                error={fieldError('region_id', errors)}
              />
            ) : canAddRegion ? (
              <Field
                name="region_name"
                label={t('branch.region')}
                dir="auto"
                maxLength={200}
                hint={t('branch.firstRegion')}
                error={fieldError('region_id', errors)}
              />
            ) : (
              <p role="alert" className="text-sm font-semibold">
                {t('branch.noRegion')}
              </p>
            )}
            <div role="group" aria-label={t('branch.location')} className="flex flex-col gap-1.5">
              <span className="text-sm font-semibold">
                {t('branch.location')}{' '}
                <span className="font-normal text-muted-foreground">{t('optional')}</span>
              </span>
              <input type="hidden" name="lat" value={point?.lat ?? ''} />
              <input type="hidden" name="lng" value={point?.lng ?? ''} />
              <BranchMap
                className="h-56"
                isOwn={company.isOwn}
                branches={around.branches.filter((b) => b.id !== branch?.id)}
                own={around.own.filter((o) => o.id !== branch?.id)}
                tiles={around.tiles}
                placed={point}
                onPlace={setPoint}
              />
              <p role="status" className="text-xs text-muted-foreground">
                {point ? (
                  <>
                    {t('branch.placedAt')}{' '}
                    <bdi dir="ltr">{`${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}`}</bdi>
                  </>
                ) : (
                  t('branch.clickMap')
                )}
              </p>
              {point ? (
                <button
                  type="button"
                  className={buttonClass('text', 'self-start')}
                  onClick={() => setPoint(null)}
                >
                  {t('branch.clearLocation')}
                </button>
              ) : null}
            </div>
            {branch ? null : (
              <PicturePicker drafts={drafts} onChange={setDrafts} today={today} optional />
            )}
            {branch?.approved ? (
              <Field
                name="reason"
                label={t('reason')}
                optional
                maxLength={2000}
                hint={t('approvedEdit')}
                error={fieldError('reason', errors)}
              />
            ) : null}
          </>
        )
      }
    </FormDialog>
  )
}

'use client'

import Image from 'next/image'
import { useLocale, useTranslations } from 'next-intl'
import { useId, useRef, useState } from 'react'

import { buttonClass } from '@/components/ui/button'
import { Icon } from '@/components/ui/icon'
import { useRouter } from '@/i18n/navigation'
import type { SaveState } from '@/lib/records/types'
import { cn } from '@/lib/utils'

import { CONTROL, FormDialog } from './form-dialog'
import {
  draftsOf,
  forget,
  sendPictures,
  undescribed,
  type PictureDraft,
  type PictureSubject
} from './pictures'

/**
 * Chooses pictures and says what each shows. Its inputs have no names on
 * purpose: files are sent one at a time by `sendPictures`, not with the form.
 */
export function PicturePicker({
  drafts,
  onChange,
  today,
  optional
}: {
  drafts: PictureDraft[]
  onChange: (drafts: PictureDraft[]) => void
  today: string
  optional?: boolean
}) {
  const t = useTranslations('Records.pictures')
  const common = useTranslations('Records')
  const id = useId()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const add = (files: Iterable<File>) => onChange([...drafts, ...draftsOf(files)])
  const change = (key: string, what: Partial<PictureDraft>) =>
    onChange(drafts.map((d) => (d.key === key ? { ...d, ...what } : d)))

  return (
    <div role="group" aria-labelledby={`${id}-label`} className="flex flex-col gap-3 text-sm">
      <span id={`${id}-label`} className="font-semibold">
        {t('label')}
        {optional ? (
          <span className="font-normal text-muted-foreground"> {common('optional')}</span>
        ) : null}
      </span>
      {drafts.length ? (
        <ul className="flex flex-col gap-4">
          {drafts.map((d) => (
            <li key={d.key} className="flex gap-3 border-t border-border pt-3">
              <Image
                src={d.preview}
                alt=""
                width={64}
                height={64}
                unoptimized
                className="size-16 shrink-0 rounded-sm bg-muted object-cover"
              />
              <div className="flex min-w-0 flex-1 flex-col gap-2">
                <span className="truncate text-xs text-muted-foreground">
                  <bdi>{d.file.name}</bdi>
                </span>
                {d.problem ? (
                  <span id={`${d.key}-problem`} role="alert" className="font-semibold">
                    {t(`refused.${d.problem}`)}
                  </span>
                ) : null}
                <label className="flex flex-col gap-1">
                  {t('text')}
                  <input
                    className={CONTROL}
                    dir="auto"
                    maxLength={300}
                    autoComplete="off"
                    value={d.text}
                    placeholder={t('textExample')}
                    aria-invalid={d.problem === 'text' || undefined}
                    aria-describedby={d.problem ? `${d.key}-problem` : undefined}
                    onChange={(e) =>
                      change(d.key, {
                        text: e.target.value,
                        ...(d.problem === 'text' ? { problem: undefined } : {})
                      })
                    }
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span>
                    {t('day')} <span className="text-muted-foreground">{common('optional')}</span>
                  </span>
                  <input
                    type="date"
                    className={CONTROL}
                    max={today}
                    value={d.day}
                    aria-invalid={d.problem === 'day' || undefined}
                    onChange={(e) => change(d.key, { day: e.target.value })}
                  />
                </label>
                <button
                  type="button"
                  className={buttonClass('text', 'self-start')}
                  onClick={() => {
                    forget([d])
                    onChange(drafts.filter((other) => other.key !== d.key))
                  }}
                >
                  <span>
                    {t('leaveOut')} <span className="sr-only">{d.file.name}</span>
                  </span>
                </button>
              </div>
            </li>
          ))}
        </ul>
      ) : null}
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          setOver(false)
          add(e.dataTransfer.files)
        }}
        className={cn(
          'flex flex-col items-center gap-3 rounded-md border-2 border-dashed border-input p-4',
          over && 'bg-muted'
        )}
      >
        <Icon name="camera" className="size-6" />
        <span>{t('drop')}</span>
        <button
          type="button"
          className={buttonClass('outline')}
          onClick={() => input.current?.click()}
        >
          {t('choose')}
        </button>
        <span className="text-center text-xs text-muted-foreground">{t('kinds')}</span>
        <input
          ref={input}
          type="file"
          multiple
          hidden
          aria-label={t('choose')}
          accept="image/jpeg,image/png,image/webp"
          onChange={(e) => {
            add(e.target.files ?? [])
            // The same file can be chosen again after it was left out.
            e.target.value = ''
          }}
        />
      </div>
    </div>
  )
}

/** Adds pictures to a branch or a product (FR-069). */
export function PictureUpload({
  subject,
  name,
  today,
  look = 'primary'
}: {
  subject: PictureSubject
  /** The branch or product, so the form says where the pictures go. */
  name: string
  today: string
  look?: 'primary' | 'outline'
}) {
  const t = useTranslations('Records.pictures')
  const locale = useLocale()
  const router = useRouter()
  const [drafts, setDrafts] = useState<PictureDraft[]>([])

  async function save(form: FormData): Promise<SaveState> {
    if (!drafts.length) return { status: 'error', fields: {}, code: 'noPictures' }
    const marked = undescribed(drafts)
    if (marked) {
      setDrafts(marked)
      return { status: 'error', fields: {}, code: 'describe' }
    }
    const { refused, sent } = await sendPictures(
      drafts,
      subject,
      locale,
      String(form.get('tenant') ?? '')
    )
    setDrafts(refused)
    if (refused.length < drafts.length) router.refresh()
    return refused.length
      ? { status: 'error', fields: {}, code: 'picturesLeft' }
      : { status: 'saved', sent }
  }

  return (
    <FormDialog
      look={look}
      trigger={
        <>
          <Icon name="camera" />
          {t('add')}
        </>
      }
      title={t('add')}
      subtitle={name}
      submit={t('save')}
      savedText={(sent) => t(sent ? 'saved' : 'savedNotSent')}
      action={save}
      onOpen={() => {
        forget(drafts)
        setDrafts([])
      }}
    >
      {() => <PicturePicker drafts={drafts} onChange={setDrafts} today={today} />}
    </FormDialog>
  )
}

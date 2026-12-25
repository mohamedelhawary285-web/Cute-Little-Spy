'use client'

import type { StoreImage } from '@cute-little-spy/api-client'
import Image from 'next/image'
import { useLocale, useTranslations } from 'next-intl'
import { useRef } from 'react'

import { buttonClass } from '@/components/ui/button'
import { savePicture } from '@/lib/records/actions'
import { formatDay } from '@/lib/records/format'
import { cn } from '@/lib/utils'

import { Field, FormDialog } from './form-dialog'
import { StateTag } from './price-text'
import { RemoveForm } from './remove-form'

type Access = { canEdit: boolean; canRemoveApproved: boolean }

/** The pictures of one branch or product, newest first, the newest one large. */
export function PictureGallery({
  pictures,
  access,
  today
}: {
  pictures: ReadonlyArray<StoreImage>
  access: Access
  today: string
}) {
  return (
    <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {pictures.map((p, i) => (
        <li key={p.id} className={cn(i === 0 && 'col-span-2 row-span-2')}>
          <Picture picture={p} large={i === 0} access={access} today={today} />
        </li>
      ))}
    </ul>
  )
}

function Picture({
  picture: p,
  large,
  access,
  today
}: {
  picture: StoreImage
  large: boolean
  access: Access
  today: string
}) {
  const t = useTranslations('Records.pictures')
  const locale = useLocale()
  const dialog = useRef<HTMLDialogElement>(null)
  const text = p.alt_text ?? t('noText')
  const day = p.taken_on ? formatDay(locale, p.taken_on) : null
  const approved = p.review_state === 'approved'
  // A record someone is reviewing cannot be changed (spec 005).
  const open = approved || ['draft', 'correction_requested'].includes(p.review_state)
  const caption = (
    <>
      <bdi>{text}</bdi>
      {day ? (
        <>
          {locale === 'ar' ? '، ' : ', '}
          <bdi className="whitespace-nowrap">{day}</bdi>
        </>
      ) : null}
    </>
  )

  return (
    <figure className="relative flex h-full flex-col overflow-hidden rounded-sm bg-muted">
      {p.src ? (
        <button
          type="button"
          onClick={() => dialog.current?.showModal()}
          className="block flex-1 cursor-pointer focus-visible:outline-2 focus-visible:-outline-offset-4 focus-visible:outline-foreground"
        >
          <Image
            src={p.src}
            alt={text}
            width={large ? 800 : 400}
            height={large ? 600 : 300}
            unoptimized
            loading={large ? 'eager' : 'lazy'}
            className="aspect-4/3 size-full object-cover"
          />
          <span className="sr-only">{t('open')}</span>
        </button>
      ) : (
        // A picture on someone else's site is never loaded from here (V26).
        <div className="flex aspect-4/3 flex-1 flex-col items-start justify-center gap-2 p-4 text-sm">
          {p.url ? (
            <a href={p.url} target="_blank" rel="noreferrer" className="underline">
              {t('elsewhere')}
            </a>
          ) : (
            t('notLoaded')
          )}
        </div>
      )}
      <figcaption className="flex flex-wrap items-center gap-2 bg-background pt-2 text-xs">
        <span className="min-w-0 flex-1 break-words">{caption}</span>
        {approved ? null : <StateTag state={p.review_state} />}
      </figcaption>
      {access.canEdit && open ? (
        <div className="flex flex-wrap gap-x-4 bg-background">
          <FormDialog
            look="text"
            trigger={
              <span>
                {t('edit')} <span className="sr-only">{text}</span>
              </span>
            }
            title={t('editTitle')}
            submit={t('editSave')}
            savedText={(sent) => t(sent ? 'edited' : 'editedNotSent')}
            action={savePicture}
          >
            {(errors) => (
              <PictureFields picture={p} errors={errors} approved={approved} today={today} />
            )}
          </FormDialog>
          {!approved || access.canRemoveApproved ? (
            <RemoveForm kind="picture" id={p.id} what={text} approved={approved} />
          ) : null}
        </div>
      ) : null}
      {p.src ? (
        <dialog
          ref={dialog}
          aria-label={text}
          className="m-auto max-h-dvh max-w-dvw rounded-md border border-input bg-card p-4 text-foreground backdrop:bg-background/80"
        >
          <div className="flex flex-col gap-3">
            <Image
              src={p.src}
              alt={text}
              width={1600}
              height={1200}
              unoptimized
              loading="lazy"
              className="h-auto max-h-[75dvh] w-auto max-w-full object-contain"
            />
            <div className="flex items-center justify-between gap-4 text-sm">
              <p>{caption}</p>
              <button
                type="button"
                className={buttonClass('outline')}
                onClick={() => dialog.current?.close()}
              >
                {t('close')}
              </button>
            </div>
          </div>
        </dialog>
      ) : null}
    </figure>
  )
}

function PictureFields({
  picture,
  errors,
  approved,
  today
}: {
  picture: StoreImage
  errors: Record<string, string>
  approved: boolean
  today: string
}) {
  const t = useTranslations('Records')
  const error = (name: string) =>
    errors[name] ? t(`fieldErrors.${name}.${errors[name]}`) : undefined
  return (
    <>
      <input type="hidden" name="id" value={picture.id} />
      <Field
        name="alt_text"
        label={t('pictures.text')}
        dir="auto"
        maxLength={300}
        defaultValue={picture.alt_text ?? undefined}
        error={error('alt_text')}
      />
      <Field
        name="taken_on"
        label={t('pictures.day')}
        optional
        type="date"
        max={today}
        defaultValue={picture.taken_on ?? undefined}
        error={error('taken_on')}
      />
      {approved ? (
        <Field
          name="reason"
          label={t('reason')}
          optional
          maxLength={2000}
          hint={t('approvedEdit')}
          error={error('reason')}
        />
      ) : null}
    </>
  )
}

'use client'

import { unstable_rethrow } from 'next/navigation'
import { useTranslations } from 'next-intl'
import {
  useEffect,
  useId,
  useRef,
  useState,
  useTransition,
  type ReactNode,
  type SyntheticEvent
} from 'react'

import { buttonClass } from '@/components/ui/button'
import type { SaveState } from '@/lib/records/types'

import { useFormTeam } from './form-team'

type Problem = Extract<SaveState, { status: 'error' }>

/**
 * A button that opens one form in a dialog, so the page behind it stays where
 * it was (SC-016). The browser's own dialog keeps the focus inside, closes on
 * Escape and gives the focus back to the button.
 *
 * What was typed survives a refusal: the form is sent by script, because a
 * form action would clear its fields after every answer.
 */
export function FormDialog({
  trigger,
  look = 'outline',
  title,
  subtitle,
  submit,
  savedText,
  action,
  onOpen,
  children
}: {
  trigger: ReactNode
  look?: 'primary' | 'outline' | 'text'
  title: string
  subtitle?: string
  submit: string
  /** What to say after saving; null when the row itself is gone. */
  savedText: ((sent: boolean) => string) | null
  action: (form: FormData) => Promise<SaveState>
  /** Clears what the form keeps outside its fields. */
  onOpen?: () => void
  children: (fieldErrors: Record<string, string>) => ReactNode
}) {
  const t = useTranslations('Records')
  const titleId = useId()
  const dialog = useRef<HTMLDialogElement>(null)
  const [open, setOpen] = useState(false)
  const team = useFormTeam()
  // The team when it was opened: the page behind may be drawn again for another.
  const [drawnFor, setDrawnFor] = useState(team)
  const [saved, setSaved] = useState<string | null>(null)
  const [problem, setProblem] = useState<Problem | null>(null)
  const [pending, start] = useTransition()

  useEffect(() => {
    if (open) dialog.current?.showModal()
  }, [open])
  useEffect(() => {
    if (problem) dialog.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
  }, [problem])

  function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    start(async () => {
      let answer: SaveState
      try {
        answer = await action(form)
      } catch (cause) {
        // A redirect travels as an error and is not one.
        unstable_rethrow(cause)
        answer = { status: 'error', fields: {}, code: 'unknown' }
      }
      if (answer.status === 'error') {
        // In a transition like the form's own changes, so that both are on the
        // page when the first field with an error gets the focus.
        const refusal = answer
        start(() => setProblem(refusal))
        return
      }
      setSaved(savedText?.(answer.sent) ?? null)
      dialog.current?.close()
    })
  }

  return (
    <div className="inline-flex flex-col items-start gap-1">
      <button
        type="button"
        className={buttonClass(look)}
        onClick={() => {
          setSaved(null)
          setProblem(null)
          setDrawnFor(team)
          onOpen?.()
          setOpen(true)
        }}
      >
        {trigger}
      </button>
      <span role="status" className="text-xs text-foreground">
        {saved}
      </span>
      {open ? (
        <dialog
          ref={dialog}
          aria-labelledby={titleId}
          onClose={() => setOpen(false)}
          className="m-auto max-h-dvh w-96 overflow-y-auto rounded-md border border-input bg-card p-5 text-start text-base font-normal whitespace-normal text-foreground backdrop:bg-background/80"
        >
          <form onSubmit={send} noValidate className="flex flex-col gap-4">
            <input type="hidden" name="tenant" value={drawnFor ?? ''} />
            <div>
              <h2 id={titleId} className="text-lg font-semibold">
                {title}
              </h2>
              {subtitle ? <p className="text-sm text-muted-foreground">{subtitle}</p> : null}
            </div>
            {children(problem?.fields ?? {})}
            {problem?.code ? (
              <p role="alert" className="text-sm font-semibold">
                {t(`errors.${problem.code}`)}
              </p>
            ) : null}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                className={buttonClass('outline')}
                onClick={() => dialog.current?.close()}
              >
                {t('cancel')}
              </button>
              <button type="submit" disabled={pending} className={buttonClass('primary')}>
                {pending ? t('saving') : submit}
              </button>
            </div>
          </form>
        </dialog>
      ) : null}
    </div>
  )
}

export const CONTROL =
  'min-h-11 w-full rounded-md border border-input bg-card px-3 text-base text-foreground placeholder:text-muted-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foreground aria-invalid:border-2'

/** A labelled control with its hint and its error, both read out with it. */
export function Field({
  name,
  label,
  error,
  hint,
  optional,
  options,
  multiline,
  ...rest
}: {
  name: string
  label: string
  error?: string
  hint?: string
  optional?: boolean
  /** Turns the field into a list of choices. */
  options?: ReadonlyArray<{ value: string; label: string }>
  /** For a text of several lines. */
  multiline?: boolean
  onChange?: (event: { target: { value: string } }) => void
  defaultValue?: string
  max?: string
  type?: 'text' | 'date'
  inputMode?: 'decimal'
  placeholder?: string
  maxLength?: number
  list?: string
  dir?: 'ltr' | 'auto'
}) {
  const t = useTranslations('Records')
  const id = useId()
  const described = [hint ? `${id}-hint` : '', error ? `${id}-error` : ''].join(' ').trim()
  const control = {
    id,
    name,
    className: CONTROL,
    'aria-invalid': error ? true : undefined,
    'aria-describedby': described || undefined
  } as const
  return (
    <div className="flex min-w-0 flex-col gap-1.5 text-sm">
      <label htmlFor={id} className="font-semibold">
        {label}
        {optional ? (
          <span className="font-normal text-muted-foreground"> {t('optional')}</span>
        ) : null}
      </label>
      {options ? (
        <select {...control} defaultValue={rest.defaultValue} onChange={rest.onChange}>
          {options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      ) : multiline ? (
        <textarea
          {...control}
          rows={3}
          dir="auto"
          maxLength={rest.maxLength}
          defaultValue={rest.defaultValue}
          className={`${CONTROL} py-2`}
        />
      ) : (
        <input {...control} autoComplete="off" {...rest} />
      )}
      {hint ? (
        <span id={`${id}-hint`} className="text-xs text-muted-foreground">
          {hint}
        </span>
      ) : null}
      {error ? (
        <span id={`${id}-error`} className="font-semibold">
          {error}
        </span>
      ) : null}
    </div>
  )
}

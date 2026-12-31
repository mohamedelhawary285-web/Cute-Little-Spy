'use client'

import { useTranslations } from 'next-intl'
import { useState, type ReactNode } from 'react'

import { cn } from '@/lib/utils'

/** Fields share one rounded frame; a wrong one makes the frame thicker (T012). */
export function Fields({ invalid, children }: { invalid: boolean; children: ReactNode }) {
  return (
    <div
      className={cn(
        'divide-y divide-border rounded-account-field border border-input text-start',
        invalid && 'divide-foreground border-2 border-foreground'
      )}
    >
      {children}
    </div>
  )
}

type FieldProps = { invalid: boolean; describedBy?: string; onEdit: () => void }

export const LABEL =
  'flex min-w-0 flex-1 flex-col rounded-account-field px-4 pt-2 pb-1.5 has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-muted-foreground'
export const INPUT =
  'min-h-7 w-full bg-transparent text-account-base text-foreground outline-none rtl:text-right'

export function EmailField({
  invalid,
  describedBy,
  onEdit,
  autoComplete = 'username',
  readOnly
}: FieldProps & {
  /** Off where it is somebody else's address. */
  autoComplete?: 'username' | 'off'
  /** While it is being sent: the answer is about this address. */
  readOnly?: boolean
}) {
  const t = useTranslations('Account')
  return (
    <div className="flex">
      <label className={LABEL}>
        <span className="text-account-xs text-muted-foreground">{t('email')}</span>
        <input
          name="email"
          type="email"
          autoComplete={autoComplete}
          readOnly={readOnly}
          dir="ltr"
          required
          onChange={onEdit}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className={INPUT}
        />
      </label>
    </div>
  )
}

export function NameField({ label, invalid, describedBy, onEdit }: FieldProps & { label: string }) {
  return (
    <div className="flex">
      <label className={LABEL}>
        <span className="text-account-xs text-muted-foreground">{label}</span>
        <input
          name="name"
          autoComplete="name"
          dir="auto"
          required
          onChange={onEdit}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className={INPUT}
        />
      </label>
    </div>
  )
}

export function PasswordField({
  label,
  name = 'password',
  autoComplete,
  invalid,
  describedBy,
  onEdit
}: Omit<FieldProps, 'onEdit'> & {
  label: string
  name?: 'password' | 'confirm'
  autoComplete: 'current-password' | 'new-password'
  onEdit: (value: string) => void
}) {
  const t = useTranslations('Account')
  const [show, setShow] = useState(false)
  return (
    <div className="flex items-center">
      <label className={LABEL}>
        <span className="text-account-xs text-muted-foreground">{label}</span>
        <input
          name={name}
          type={show ? 'text' : 'password'}
          autoComplete={autoComplete}
          required
          onChange={(event) => onEdit(event.target.value)}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className={INPUT}
        />
      </label>
      <button
        type="button"
        onClick={() => setShow((value) => !value)}
        className="min-h-11 min-w-15 cursor-pointer rounded-account-field px-4 text-account-sm text-foreground underline underline-offset-4 focus-visible:outline-3 focus-visible:outline-muted-foreground"
      >
        {show ? t('hide') : t('show')}
      </button>
    </div>
  )
}

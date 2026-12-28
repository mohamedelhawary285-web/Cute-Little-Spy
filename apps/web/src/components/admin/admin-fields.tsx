'use client'

import { useLocale } from 'next-intl'
import type { ReactNode, Ref } from 'react'

import { Fields, INPUT, LABEL } from '@/components/account/fields'

/** The fields of the regions and assignments dialogs (spec 002 T073). */

export function TextField({
  label,
  name,
  language,
  defaultValue,
  maxLength,
  invalid,
  describedBy,
  onEdit
}: {
  label: string
  name: string
  /** What is typed is in this language, whatever the page is in. */
  language: 'en' | 'ar'
  defaultValue?: string
  maxLength: number
  invalid: boolean
  describedBy?: string
  onEdit: () => void
}) {
  return (
    <Fields invalid={invalid}>
      <label className={LABEL}>
        <span className="text-account-xs text-muted-foreground">{label}</span>
        <input
          name={name}
          lang={language}
          dir={language === 'ar' ? 'rtl' : 'ltr'}
          autoComplete="off"
          required
          maxLength={maxLength}
          defaultValue={defaultValue}
          onChange={onEdit}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className={`${INPUT} ltr:text-left`}
        />
      </label>
    </Fields>
  )
}

export function SelectField({
  label,
  name,
  value,
  invalid = false,
  describedBy,
  onPick,
  children
}: {
  label: string
  name: string
  value: string
  invalid?: boolean
  describedBy?: string
  onPick: (value: string) => void
  children: ReactNode
}) {
  return (
    <Fields invalid={invalid}>
      <label className={LABEL}>
        <span className="text-account-xs text-muted-foreground">{label}</span>
        <select
          name={name}
          value={value}
          onChange={(event) => onPick(event.target.value)}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className="min-h-8 w-full cursor-pointer bg-background text-account-base text-foreground outline-none"
        >
          {children}
        </select>
      </label>
    </Fields>
  )
}

export function SearchField({
  ref,
  label,
  value,
  onSearch
}: {
  ref?: Ref<HTMLInputElement>
  label: string
  value: string
  onSearch: (value: string) => void
}) {
  return (
    <Fields invalid={false}>
      <label className={LABEL}>
        <span className="text-account-xs text-muted-foreground">{label}</span>
        <input
          ref={ref}
          type="search"
          dir="auto"
          autoComplete="off"
          value={value}
          onChange={(event) => onSearch(event.target.value)}
          // In a dialog, Enter would send the form.
          onKeyDown={(event) => {
            if (event.key === 'Enter') event.preventDefault()
          }}
          className={INPUT}
        />
      </label>
    </Fields>
  )
}

/** "A, B and C" in the language of the page, each name in its own direction. */
export function NameList({ names }: { names: string[] }) {
  const locale = useLocale()
  return new Intl.ListFormat(locale, { type: 'conjunction' })
    .formatToParts(names)
    .map((part, index) =>
      part.type === 'element' ? <bdi key={index}>{part.value}</bdi> : part.value
    )
}

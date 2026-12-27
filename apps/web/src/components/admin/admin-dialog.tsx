'use client'

import { useEffect, useId, type ReactNode, type RefObject } from 'react'

import { TITLE_TYPE } from '@/components/account/account-ui'
import { cn } from '@/lib/utils'

/**
 * A dialog of the approved design (spec 002 T035): in the middle of a wide
 * page, from the bottom on a phone. It is open for as long as it is rendered.
 * The browser keeps the focus inside, and Escape closes it.
 */
export function AdminDialog({
  ref,
  size,
  title,
  subtitle,
  corner,
  onClose,
  children
}: {
  ref: RefObject<HTMLDialogElement | null>
  size: 'form' | 'question'
  title: string
  subtitle?: ReactNode
  /** Beside the title. */
  corner?: ReactNode
  onClose: () => void
  children: ReactNode
}) {
  const titleId = useId()
  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal()
  }, [ref])

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onClose={onClose}
      className={cn(
        'mx-0 mt-auto mb-0 max-h-[95dvh] w-full max-w-none overflow-y-auto rounded-t-account-sheet border-border bg-background px-5 py-6 text-start text-foreground backdrop:bg-foreground/50 sm:m-auto sm:rounded-account-sheet sm:border sm:p-7 dark:backdrop:bg-background/70',
        size === 'form' ? 'sm:w-140' : 'sm:w-115'
      )}
    >
      <div className="flex flex-col gap-5.5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2
              id={titleId}
              className={cn(TITLE_TYPE, size === 'form' ? 'text-xl' : 'text-account-question')}
            >
              {title}
            </h2>
            {subtitle ? <p className="text-muted-foreground">{subtitle}</p> : null}
          </div>
          {corner}
        </div>
        {children}
      </div>
    </dialog>
  )
}

/** The way out first, then the action: beside each other, or the action on top on a phone. */
export function DialogButtons({ children }: { children: ReactNode }) {
  return <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">{children}</div>
}

import type { ReactNode, Ref } from 'react'

import { cn } from '@/lib/utils'

/** The parts of the approved account design (spec 002 T012), shared with My area. */

const RING =
  'focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-muted-foreground'

/** The type of an account page: set once, on its outermost element. */
export const ACCOUNT_TYPE =
  'font-account-latin text-account-base leading-account-latin rtl:font-account-arabic rtl:leading-account-arabic'

export const ACCOUNT_LINK = cn(
  'inline-flex min-h-11 cursor-pointer items-center justify-center rounded-account-field text-foreground underline underline-offset-4',
  RING
)

export function accountButton(look: 'primary' | 'quiet', className?: string): string {
  return cn(
    'inline-flex min-h-12.5 cursor-pointer items-center justify-center gap-2.5 rounded-account-button px-6 py-2 text-account-base font-semibold aria-disabled:cursor-wait',
    RING,
    look === 'primary' ? 'bg-primary text-primary-foreground' : 'bg-muted text-foreground',
    className
  )
}

/** The set of a title's lines, for a heading of any size. */
export const TITLE_TYPE =
  'text-balance font-semibold leading-account-title-latin tracking-account-title-latin rtl:leading-account-title-arabic rtl:tracking-arabic'

const TITLE_SIZES = {
  page: 'text-account-xl',
  signIn: 'text-account-area',
  area: 'text-account-area-phone lg:text-account-area'
}

export function AccountTitle({
  size = 'page',
  ref,
  children
}: {
  size?: keyof typeof TITLE_SIZES
  ref?: Ref<HTMLHeadingElement>
  children: ReactNode
}) {
  return (
    <h1
      ref={ref}
      tabIndex={ref ? -1 : undefined}
      className={cn(TITLE_TYPE, 'outline-none', TITLE_SIZES[size])}
    >
      {children}
    </h1>
  )
}

/** A title with the sentence that explains it. */
export function AccountIntro({
  title,
  titleRef,
  children
}: {
  title: ReactNode
  titleRef?: Ref<HTMLHeadingElement>
  children: ReactNode
}) {
  return (
    <div className="flex flex-col gap-2">
      <AccountTitle ref={titleRef}>{title}</AccountTitle>
      {children}
    </div>
  )
}

export function SmallText({ children }: { children: ReactNode }) {
  return <p className="text-account-sm text-balance text-muted-foreground">{children}</p>
}

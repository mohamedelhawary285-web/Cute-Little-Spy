import type { ReactNode } from 'react'

import { Logo } from '@/components/brand/logo'
import type { Look } from '@/components/brand/logo-look'
import { cn } from '@/lib/utils'

import { LogoTile } from './account-logo'
import { ACCOUNT_TYPE } from './account-ui'

/** The page beside the navigation, 640 px at most (spec 002 T012, "My area"). */
export function AreaMain({ children }: { children: ReactNode }) {
  return (
    <main className={cn('min-w-0 flex-1 px-4 pt-4 pb-8 lg:px-10 lg:py-12', ACCOUNT_TYPE)}>
      <div className="mx-auto flex max-w-160 flex-col gap-7">{children}</div>
    </main>
  )
}

/** Nothing to list: what happened, and what to do now. */
export function AreaMessage({
  title,
  text,
  look,
  children
}: {
  title: string
  text: string
  /** With a logo, except where something failed. */
  look?: Look
  children?: ReactNode
}) {
  return (
    <AreaMain>
      <div className="flex flex-col items-center gap-4 text-center">
        {look ? (
          <LogoTile>
            <Logo name={null} look={look} className="h-auto w-37.5" />
          </LogoTile>
        ) : null}
        <div className="flex flex-col gap-1.5">
          <h1 className="text-account-lg font-semibold">{title}</h1>
          <p>{text}</p>
        </div>
        {children}
      </div>
    </AreaMain>
  )
}

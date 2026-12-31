import type { ReactNode } from 'react'

import { LogoTile } from '@/components/account/account-logo'
import { ACCOUNT_TYPE, AccountTitle } from '@/components/account/account-ui'
import { Logo } from '@/components/brand/logo'
import { cn } from '@/lib/utils'

/** The frame of the administration pages and their messages (spec 002 T073). */

export function AdminMain({ children }: { children: ReactNode }) {
  return (
    <main
      className={cn(
        'flex min-w-0 flex-col gap-5 px-4 pt-4 pb-6 lg:gap-7 lg:px-10 lg:pt-12 lg:pb-8',
        ACCOUNT_TYPE
      )}
    >
      {children}
    </main>
  )
}

export function AdminHead({
  title,
  intro,
  children
}: {
  title: string
  intro: string
  children?: ReactNode
}) {
  return (
    <div className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between md:gap-8">
      <div className="flex max-w-160 flex-col gap-1.5">
        <AccountTitle size="area">{title}</AccountTitle>
        <p className="text-pretty text-muted-foreground">{intro}</p>
      </div>
      {children}
    </div>
  )
}

export function PageMessage({
  title,
  text,
  logo,
  children
}: {
  title: string
  text?: string
  logo?: boolean
  children?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center gap-4 text-center">
      {logo ? (
        <LogoTile>
          <Logo name={null} look={[0.9, -0.6]} className="h-auto w-37.5" />
        </LogoTile>
      ) : null}
      <div className="flex flex-col gap-1.5">
        <h2 className="text-account-lg font-semibold">{title}</h2>
        {text ? <p>{text}</p> : null}
      </div>
      {children}
    </div>
  )
}

export function PageLoading({ label }: { label: string }) {
  return (
    <div className="flex flex-col gap-4">
      <p role="status" className="sr-only">
        {label}
      </p>
      {['h-7.5 w-9/20', 'h-11', 'h-11', 'h-11'].map((size, index) => (
        <div key={index} aria-hidden="true" className={`rounded-md bg-muted ${size}`} />
      ))}
    </div>
  )
}

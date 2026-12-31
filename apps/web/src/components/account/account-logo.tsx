import type { ReactNode } from 'react'

import { Logo } from '@/components/brand/logo'
import type { Look } from '@/components/brand/logo-look'
import { cn } from '@/lib/utils'

/** In the dark theme the logo sits on a light rounded tile (spec 002 T012). */
export function LogoTile({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div
      className={cn(
        'self-center dark:rounded-account-panel dark:bg-logo-tile dark:px-4 dark:py-2',
        className
      )}
    >
      {children}
    </div>
  )
}

/** The still logo of every account page but sign-in. */
export function AccountLogo({ look }: { look?: Look }) {
  return (
    <LogoTile>
      <Logo name="LCCS" look={look} className="h-auto w-40 sm:w-45" />
    </LogoTile>
  )
}

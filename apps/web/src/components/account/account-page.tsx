import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

import { ACCOUNT_TYPE } from './account-ui'
import { OtherLanguage } from './other-language'

/** The centred column of the approved account design (spec 002 T012). */
export function AccountPage({ logo, children }: { logo: ReactNode; children: ReactNode }) {
  return (
    <div className={cn('flex min-h-dvh flex-col', ACCOUNT_TYPE)}>
      <main className="mx-auto flex w-full max-w-110 flex-1 flex-col gap-6 px-5 pt-7 text-center sm:justify-center sm:px-6 sm:pt-10">
        {logo}
        {children}
      </main>
      <footer className="flex justify-center p-4">
        <OtherLanguage />
      </footer>
    </div>
  )
}

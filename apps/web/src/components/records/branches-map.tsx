'use client'

import type { ComponentProps } from 'react'

import { BranchMap } from '@/components/map/branch-map'
import { useRouter } from '@/i18n/navigation'

/** The map of the branches page: pressing a branch opens it below. */
export function BranchesMap({
  href,
  ...map
}: { href: string } & Omit<ComponentProps<typeof BranchMap>, 'onChoose' | 'placed' | 'onPlace'>) {
  const router = useRouter()
  return (
    <BranchMap {...map} onChoose={(id) => router.push(`${href}?branch=${id}`, { scroll: false })} />
  )
}

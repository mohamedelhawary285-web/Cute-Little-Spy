'use client'

import { useTranslations } from 'next-intl'
import type { ReactNode } from 'react'

import type { Problem } from '@/lib/admin/regions'

/** The team the page was opened for: every change names it (FR-041). */
export type Team = { id: string; country: string }

export type Notice =
  | {
      done: 'added' | 'addedInside' | 'moved' | 'movedTop' | 'saved' | 'deleted'
      region: string
      parent?: string
    }
  | { problem: Problem; region: string }

/** The words for a refusal. The API's own text is never shown. */
export function useRegionWords() {
  const t = useTranslations('Admin.regions')
  return (problem: Problem, name: string): ReactNode =>
    t.rich(`problems.${problem === 'nameEn' || problem === 'nameAr' ? 'names' : problem}`, {
      region: () => <bdi>{name}</bdi>
    })
}

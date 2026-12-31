'use client'

import { useTranslations } from 'next-intl'
import type { ReactNode } from 'react'

import type { Problem } from '@/lib/admin/assignments'

/** The team the page was opened for: every change names it (FR-041). */
export type Team = { id: string }

export type Notice =
  | { done: 'assigned' | 'withdrawn'; person: string; region: string }
  | { problem: Problem; person: string }

/** The words for a refusal. The API's own text is never shown. */
export function useAssignmentWords() {
  const t = useTranslations('Admin.assignments')
  return (problem: Problem, person: string): ReactNode =>
    t.rich(`problems.${problem}`, { person: () => <bdi>{person}</bdi> })
}

/** The name of a person, or their address, or words for a person without either. */
export function usePersonName() {
  const t = useTranslations('Admin.members')
  return (person: string | null) => person ?? t('noEmail')
}

'use client'

import { useTranslations } from 'next-intl'
import type { ReactNode } from 'react'

import { formatClock, type Problem, type Refusal } from '@/lib/admin/invitations'

import type { Team } from './invitations-board'

/** An address reads from left to right in both languages. */
export const Address = ({ children }: { children: ReactNode }) => (
  <bdi dir="ltr" className="wrap-anywhere">
    {children}
  </bdi>
)

/** The words for a refusal. The API's own text is never shown. */
export function useRefusalWords(team: Team) {
  const t = useTranslations('Admin.invitations')
  return (
    problem: Problem,
    about: { refusal: Refusal; email: string; revoking?: boolean }
  ): ReactNode => {
    switch (problem) {
      case 'address':
        return t.rich('problems.address', { address: () => <Address>name@company.com</Address> })
      case 'member':
        return t.rich('problems.member', {
          address: () => <Address>{about.email}</Address>,
          team: () => <bdi>{team.name}</bdi>
        })
      case 'limited':
        return t('problems.limited', {
          time: formatClock(about.refusal.retryAt ?? new Date().toISOString(), team.timezone)
        })
      case 'conflict': {
        const now = about.refusal.status
        return t(`faster.${now && now !== 'pending' ? now : 'other'}`)
      }
      case 'unknown':
        return t(about.revoking ? 'problems.unknownRevoke' : 'problems.unknown')
      default:
        return t(`problems.${problem}`)
    }
  }
}

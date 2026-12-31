'use client'

import { useTranslations } from 'next-intl'
import type { ReactNode } from 'react'

import {
  formatClock,
  type EmailLocale,
  type InvitationRow,
  type Problem,
  type Refusal
} from '@/lib/admin/invitations'

/** The team the page was opened for: every change names it (FR-041). */
export type Team = { id: string; name: string; timezone: string; defaultLocale: EmailLocale }

/** An invitation that can be acted on: one whose address is known. */
export type Target = Pick<InvitationRow, 'id' | 'planned'> & { email: string }

export type Notice =
  | {
      done: 'invited' | 'again' | 'revoked'
      email: string
      /** Planned regions that no longer exist and were left out. */
      dropped?: number
    }
  | { refusal: Refusal; email: string; revoking?: boolean }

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

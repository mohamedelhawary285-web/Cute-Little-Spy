import { useTranslations } from 'next-intl'

import type { AuditDetail, Subject } from '@/lib/admin/audit-detail'
import type { AuditPerson } from '@/lib/admin/audit-text'

/** The words of an entry of the activity log (spec 002 T094). */

/** The start of an id reads from left to right in both languages. */
const Code = ({ children }: { children: string }) => <bdi dir="ltr">{children}</bdi>

/** Who did it. A name stands out; everybody without one is quieter. */
export function PersonText({ person }: { person: AuditPerson }) {
  const t = useTranslations('Admin.audit.people')
  switch (person.kind) {
    case 'named':
      return <bdi>{person.name}</bdi>
    case 'erased':
      return t.rich('erased', {
        code: () => (
          <span className="font-normal text-muted-foreground">
            <Code>{person.code}</Code>
          </span>
        )
      })
    default:
      return <span className="text-muted-foreground">{t(person.kind)}</span>
  }
}

function PersonName({ person }: { person: Subject }) {
  const t = useTranslations('Admin.audit.details')
  if (person.kind === 'named') return <bdi className="font-semibold">{person.name}</bdi>
  const code = () => <Code>{person.code}</Code>
  return person.kind === 'gone' ? t.rich('memberGone', { code }) : code()
}

function RegionName({ region }: { region: Subject }) {
  const t = useTranslations('Admin.audit.details')
  if (region.kind === 'named') return <bdi>{region.name}</bdi>
  return region.kind === 'gone' ? t('regionGone') : <Code>{region.code}</Code>
}

/** What it was about. */
export function DetailText({ detail }: { detail: AuditDetail }) {
  const t = useTranslations('Admin.audit.details')
  const role = useTranslations('Account.roles')
  const kind = useTranslations('Admin.audit.kinds')
  switch (detail.kind) {
    case 'roleChanged':
      return t.rich('roleChanged', {
        person: () => <PersonName person={detail.person} />,
        from: role(detail.from),
        to: role(detail.to)
      })
    case 'personRole':
      return t.rich('personRole', {
        person: () => <PersonName person={detail.person} />,
        role: role(detail.role)
      })
    case 'handover':
    case 'roleEnded':
      return t.rich(detail.kind, { person: () => <PersonName person={detail.person} /> })
    case 'role':
      return t('role', { role: role(detail.role) })
    case 'region':
      return <RegionName region={detail.region} />
    case 'assignment':
      return t.rich('assignment', {
        person: () => <PersonName person={detail.person} />,
        region: () => <RegionName region={detail.region} />
      })
    case 'record':
      return detail.reason
        ? t.rich('reason', {
            kind: kind(detail.record),
            reason: () => <bdi>{detail.reason}</bdi>
          })
        : kind(detail.record)
    case 'switched':
      return t(detail.on ? 'on' : 'off')
  }
}

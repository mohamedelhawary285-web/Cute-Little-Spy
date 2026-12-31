import type { AssignmentOut } from '@cute-little-spy/api-client'
import { getTranslations, setRequestLocale } from 'next-intl/server'

import { accountButton, AccountTitle, SmallText } from '@/components/account/account-ui'
import { AreaMain, AreaMessage } from '@/components/account/area-parts'
import { Icon } from '@/components/ui/icon'
import { getAccess, getMyAssignments } from '@/lib/records/server'
import { orElse } from '@/lib/log'

// Per-person data: never a prerendered copy of somebody else's answer.
export const dynamic = 'force-dynamic'

/**
 * "My area" (spec 002 T030; FR-002 to FR-004): a Field Supervisor's regions,
 * grouped by what they may do there. The server decides who may open it: a
 * refusal reads no assignments at all, so no region name is ever sent to a
 * person who may not see it (audit C8). The names come with each row (R15).
 */
export default async function MyAreaPage({ params }: PageProps<'/[locale]/app/my-area'>) {
  const { locale } = await params
  setRequestLocale(locale)
  const t = await getTranslations('MyArea')
  const access = await getAccess()

  // A role that could not be read is not a refusal.
  const known = access.usableTenant !== null
  if (known && !access.isFieldSupervisor) {
    return (
      <AreaMessage title={t('refused')} text={t('only')} look={[-1, -0.2]}>
        <a href={`/${locale}/app`} className={accountButton('primary')}>
          {t('dashboard')}
        </a>
      </AreaMessage>
    )
  }

  const rows = known ? await getMyAssignments().catch(orElse('my-area', null)) : null
  if (!rows) {
    return (
      <AreaMessage title={t('broken')} text={t('brokenText')}>
        {/* A plain anchor: it asks the server for the whole page again. */}
        <a href={`/${locale}/app/my-area`} className={accountButton('primary')}>
          {t('again')}
        </a>
      </AreaMessage>
    )
  }

  const nameOf = (row: AssignmentOut) => (locale === 'ar' ? row.region_name_ar : row.region_name_en)
  const regions = rows.filter((row) => !row.revoked_at && nameOf(row))
  if (!regions.length) {
    return <AreaMessage title={t('none')} text={t('ask')} look={[0.9, -0.6]} />
  }

  const groups = [
    { heading: t('submit'), rows: regions.filter((row) => row.can_submit) },
    { heading: t('view'), rows: regions.filter((row) => !row.can_submit) }
  ].filter((group) => group.rows.length)

  return (
    <AreaMain>
      <div className="flex flex-col gap-1 px-4">
        <AccountTitle size="area">{t('title')}</AccountTitle>
        <p className="text-muted-foreground">{t('count', { count: regions.length })}</p>
      </div>
      {groups.map((group) => (
        <section key={group.heading} className="flex flex-col gap-2">
          <h2 className="px-4 font-semibold">{group.heading}</h2>
          <ul className="rounded-account-group bg-muted">
            {group.rows.map((row) => (
              <li key={row.id} className="group flex min-h-13 items-stretch gap-3 ps-4">
                <Icon name="pin" className="size-5.5 self-center text-muted-foreground" />
                <bdi className="flex flex-1 items-center border-t border-background py-2 pe-4 group-first:border-t-0">
                  {nameOf(row)}
                </bdi>
              </li>
            ))}
          </ul>
        </section>
      ))}
      <div className="-mt-3 px-4">
        <SmallText>{t('includes')}</SmallText>
      </div>
    </AreaMain>
  )
}

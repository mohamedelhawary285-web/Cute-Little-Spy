'use client'

import { useLocale, useTranslations } from 'next-intl'
import { useEffect, useState } from 'react'

import { ACCOUNT_TYPE, accountButton } from '@/components/account/account-ui'
import { Icon } from '@/components/ui/icon'
import { usePathname } from '@/i18n/navigation'

import { teamName, type Teams } from './tenant-switch'

const CHANNEL = 'team'

/**
 * Keeps two tabs from mixing two teams (spec 002 T082; FR-041, design T079).
 *
 * All tabs share one remembered team. Each page tells the others which team it
 * shows and when the server drew it; a tab with an older page of another team
 * says so. A page that starts late with an older team is answered instead. What was typed there stays
 * readable, though `apiForForm` refuses to save it. The menu around the page is
 * not drawn again when only the page changes, so from then on every link loads
 * a whole page.
 */
export function OtherTab({ all, current, at }: Teams & { at: number }) {
  const t = useTranslations('Shell.team')
  const locale = useLocale()
  const path = usePathname()
  const [chosen, setChosen] = useState<{ id: string; at: number; from: string } | null>(null)
  const elsewhere = chosen && chosen.id !== current && chosen.at > at ? chosen : null

  useEffect(() => {
    if (!current || typeof BroadcastChannel === 'undefined') return
    const channel = new BroadcastChannel(CHANNEL)
    let newest = { id: current, at }
    channel.onmessage = ({ data }) => {
      if (typeof data?.id !== 'string' || typeof data.at !== 'number') return
      // Only an older page is answered, so two of them never go on answering.
      if (data.id !== newest.id && data.at < newest.at) channel.postMessage(newest)
      if (data.at <= newest.at) return
      // The newest choice counts, also when it is this page's team again.
      newest = { id: data.id, at: data.at }
      setChosen({ ...newest, from: window.location.pathname })
    }
    channel.postMessage(newest)
    return () => channel.close()
  }, [current, at])

  useEffect(() => {
    if (!elsewhere) return
    const whole = (event: MouseEvent) => {
      if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
      const link = event.target instanceof Element ? event.target.closest('a') : null
      if (!link?.href || link.target || link.origin !== window.location.origin) return
      event.preventDefault()
      event.stopPropagation()
      window.location.assign(link.href)
    }
    document.addEventListener('click', whole, true)
    // Another page came without a link, so the menu is still the old team's.
    if (window.location.pathname !== elsewhere.from) window.location.reload()
    return () => document.removeEventListener('click', whole, true)
  }, [elsewhere, path])

  const nameOf = (id: string | null) =>
    teamName(all.find((team) => team.tenant_id === id)) ?? t('unnamed')

  return (
    <div role="status" className={ACCOUNT_TYPE}>
      {elsewhere ? (
        <div className="px-4 pt-4 lg:px-10 lg:pt-8">
          <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-account-group bg-muted px-4 py-3.5">
            <p className="flex min-w-0 flex-1 basis-75 items-start gap-2 text-account-sm font-semibold">
              <Icon name="alert" className="mt-0.5 size-5" />
              <span>
                {t.rich('elsewhere', {
                  other: () => <bdi>{nameOf(elsewhere.id)}</bdi>,
                  team: () => <bdi>{nameOf(current)}</bdi>
                })}
              </span>
            </p>
            {/* Not a Link: this has to load a whole page. */}
            <a href={`/${locale}/enter`} className={accountButton('primary')}>
              <span>{t.rich('go', { other: () => <bdi>{nameOf(elsewhere.id)}</bdi> })}</span>
            </a>
          </div>
        </div>
      ) : null}
    </div>
  )
}

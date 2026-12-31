'use client'

import { useLocale, useTranslations } from 'next-intl'
import { useRef, useState, type ComponentProps, type ReactNode } from 'react'

import { ACCOUNT_LINK, ACCOUNT_TYPE } from '@/components/account/account-ui'
import { LogoTile } from '@/components/account/account-logo'
import { Icon } from '@/components/ui/icon'
import { Link, usePathname } from '@/i18n/navigation'
import type { BuiltAdminPage } from '@/lib/admin/access'
import { companyHref, type Company } from '@/lib/records/types'
import { cn } from '@/lib/utils'

import { TeamSwitch, type Teams } from './tenant-switch'

const ROW =
  'flex min-h-11 items-center gap-3 rounded-account-field px-3 py-1 focus-visible:outline-3 focus-visible:-outline-offset-3 focus-visible:outline-foreground'

type IconName = ComponentProps<typeof Icon>['name']

export const ADMIN_ICONS: Record<BuiltAdminPage, IconName> = {
  members: 'people',
  invitations: 'mail',
  regions: 'pin',
  assignments: 'covered',
  audit: 'clock'
}

/**
 * The navigation of the approved new look (spec 002 T012, T035): a rounded
 * panel, and on a phone a menu that opens from the bottom. "My area" and the
 * Administration pages have it; the pages built before keep theirs until their
 * own approval.
 */
export function AreaNav({
  companies,
  canAnalyse,
  isFieldSupervisor,
  adminPages,
  person,
  teams,
  signOut,
  logo
}: {
  companies: Company[]
  canAnalyse: boolean
  isFieldSupervisor: boolean
  adminPages: BuiltAdminPage[]
  person: string | null
  teams: Teams
  signOut?: () => Promise<void>
  logo: { phone: ReactNode; rail: ReactNode }
}) {
  const t = useTranslations('Shell')
  const path = usePathname()
  const other = useLocale() === 'ar' ? 'en' : 'ar'
  const menu = useRef<HTMLDialogElement>(null)
  const [open, setOpen] = useState(false)

  const entry = (href: string, icon: IconName, label: string) => (
    <Link
      href={href}
      aria-current={path === href ? 'page' : undefined}
      className={cn(ROW, path === href && 'bg-primary font-semibold text-primary-foreground')}
    >
      <Icon name={icon} className="size-5.5" />
      {label}
    </Link>
  )

  const groupTitle = (text: string) => (
    <h2 className="mt-3.5 mb-0.5 px-3 text-account-sm font-semibold text-muted-foreground">
      {text}
    </h2>
  )

  const group = (heading: string, list: Company[]) =>
    list.length ? (
      <>
        {groupTitle(heading)}
        <ul>
          {list.map((c) => (
            <li key={c.id}>
              <Link href={companyHref(c.id)} className={ROW}>
                {/* We are solid and competitors are outlined (ui-contract §4). */}
                <span
                  aria-hidden="true"
                  className={cn(
                    'mx-1.25 size-3 shrink-0 rounded-full border-2 border-foreground',
                    c.isOwn && 'bg-foreground'
                  )}
                />
                <bdi className="min-w-0 break-words">{c.name}</bdi>
              </Link>
            </li>
          ))}
        </ul>
      </>
    ) : null

  const list = (
    <>
      <nav aria-label={t('main')} className="flex flex-col">
        {isFieldSupervisor ? entry('/app/my-area', 'pin', t('myArea')) : null}
        {canAnalyse ? (
          <>
            {entry('/app', 'home', t('dashboard'))}
            {entry('/app/competitors', 'eye', t('competitors'))}
            {entry('/app/comparison', 'compare', t('comparison'))}
          </>
        ) : null}
        {group(
          t('ourCompany'),
          companies.filter((c) => c.isOwn)
        )}
        {group(
          t('youFollow'),
          companies.filter((c) => !c.isOwn)
        )}
        {adminPages.length ? (
          <>
            {groupTitle(t('administration'))}
            <ul>
              {adminPages.map((page) => (
                <li key={page}>
                  {entry(`/app/admin/${page}`, ADMIN_ICONS[page], t(`admin.${page}`))}
                </li>
              ))}
            </ul>
          </>
        ) : null}
      </nav>
      <div className="mt-auto px-3 text-account-sm">
        {person ? (
          <p className="text-muted-foreground">
            {t.rich('signedInAs', { person: () => <bdi>{person}</bdi> })}
          </p>
        ) : null}
        <div className="flex gap-6">
          {signOut ? (
            <form action={signOut}>
              <button type="submit" className={ACCOUNT_LINK}>
                {t('signOut')}
              </button>
            </form>
          ) : null}
          <Link href={path} locale={other} lang={other} className={ACCOUNT_LINK}>
            {t('otherLanguage')}
          </Link>
        </div>
      </div>
    </>
  )

  return (
    <div className={cn('lg:flex', ACCOUNT_TYPE)}>
      <header className="flex items-center justify-between px-4 py-2 lg:hidden">
        <Link href="/app" aria-label={t('home')}>
          <LogoTile className="dark:px-2 dark:py-1">{logo.phone}</LogoTile>
        </Link>
        <button
          type="button"
          aria-haspopup="dialog"
          onClick={() => {
            setOpen(true)
            menu.current?.showModal()
          }}
          className="flex min-h-11 cursor-pointer items-center gap-2 rounded-account-button bg-muted px-4 text-account-sm focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-muted-foreground"
        >
          <Icon name="menu" className="size-5" />
          {t('menu')}
        </button>
      </header>
      <div className="px-4 lg:hidden">
        <TeamSwitch {...teams} on="page" />
      </div>
      {/* The browser keeps the focus inside, and Escape closes it. */}
      <dialog
        ref={menu}
        aria-label={t('menu')}
        onClose={() => setOpen(false)}
        onClick={(event) => {
          // A press on the dimmed page: the dialog itself is under its content.
          if (event.target === event.currentTarget) menu.current?.close()
        }}
        className="mx-0 mt-auto mb-0 max-h-[85dvh] w-full max-w-none rounded-t-account-sheet bg-muted text-foreground backdrop:bg-foreground/50 dark:backdrop:bg-background/70"
      >
        {open ? (
          <div className="flex flex-col gap-2 px-3 pt-2.5 pb-3">
            <span
              aria-hidden="true"
              className="h-1.25 w-9 self-center rounded-full bg-muted-foreground"
            />
            <div className="flex items-center justify-between ps-3">
              <h2 className="text-account-lg font-semibold">{t('menu')}</h2>
              <button
                type="button"
                aria-label={t('close')}
                onClick={() => menu.current?.close()}
                className="flex size-11 cursor-pointer items-center justify-center rounded-full bg-background focus-visible:outline-3 focus-visible:outline-foreground"
              >
                <Icon name="close" className="size-5" />
              </button>
            </div>
            {list}
          </div>
        ) : null}
      </dialog>
      <div className="sticky top-0 hidden h-dvh w-71 shrink-0 py-3 ps-3 lg:block">
        <div className="flex h-full flex-col gap-5 overflow-y-auto rounded-account-panel bg-muted px-3 pt-5 pb-2">
          <Link href="/app" aria-label={t('home')} className="self-start ps-3">
            <LogoTile className="dark:px-3 dark:py-1.5">{logo.rail}</LogoTile>
          </Link>
          <TeamSwitch {...teams} on="panel" />
          {list}
        </div>
      </div>
    </div>
  )
}

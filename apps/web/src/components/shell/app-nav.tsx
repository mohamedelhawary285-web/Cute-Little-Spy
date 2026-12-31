'use client'

import { useLocale, useTranslations } from 'next-intl'
import type { ReactNode } from 'react'

import { Icon } from '@/components/ui/icon'
import { Link, usePathname } from '@/i18n/navigation'
import type { BuiltAdminPage } from '@/lib/admin/access'
import { companyHref, tabsFor, type Company } from '@/lib/records/types'
import { cn } from '@/lib/utils'

import { ADMIN_ICONS, AreaNav } from './area-nav'
import { TeamSwitch, type Teams } from './tenant-switch'

/** `page` on the page itself, `true` on a page below it. */
export function currentFor(path: string, href: string): 'page' | 'true' | undefined {
  return path === href ? 'page' : path.startsWith(`${href}/`) ? 'true' : undefined
}

function Item({
  href,
  current,
  className,
  children
}: {
  href: string
  current: 'page' | 'true' | undefined
  className?: string
  children: ReactNode
}) {
  return (
    <Link
      href={href}
      aria-current={current}
      className={cn(
        'ms-3 flex min-h-11 items-center gap-3 rounded-s-full ps-5 pe-3 text-sm text-foreground',
        'focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-foreground',
        current && 'bg-background font-semibold',
        className
      )}
    >
      {children}
    </Link>
  )
}

/**
 * The side rail of the approved design (24 Dec 2026): the main pages, our
 * company, and the companies we follow with the open one's pages below it. On
 * a phone the same list opens from a bar at the top.
 */
export function AppNav({
  companies,
  canAnalyse,
  isFieldSupervisor = false,
  person = null,
  teams = { all: [], current: null },
  adminPages = [],
  signOut,
  logo
}: {
  companies: Company[]
  /** False for a Field Supervisor, who has no dashboard, comparison or campaigns (D66). */
  canAnalyse: boolean
  /** A Field Supervisor sees "My area" instead of the dashboard pages (spec 002 T030). */
  isFieldSupervisor?: boolean
  /** The name shown beside "Sign out" on the pages with the new look. */
  person?: string | null
  /** The person's teams and the one on screen (spec 002 T082). */
  teams?: Teams
  /** The Administration pages this person may read (spec 002 T046). */
  adminPages?: BuiltAdminPage[]
  /** The sign-out Server Action, passed by the server layout (spec 002 T032). */
  signOut?: () => Promise<void>
  /** Drawn by the server layout, so the logo sends no script (ui-contract §5). */
  logo: { phone: ReactNode; rail: ReactNode }
}) {
  const t = useTranslations('Shell')
  const path = usePathname()
  const locale = useLocale()
  const other = locale === 'ar' ? 'en' : 'ar'

  // Pages approved with the new look (spec 002 T012, T035) bring their own menu.
  if ((isFieldSupervisor && path === '/app/my-area') || path.startsWith('/app/admin/')) {
    return (
      <AreaNav
        key={path}
        companies={companies}
        canAnalyse={canAnalyse}
        isFieldSupervisor={isFieldSupervisor}
        adminPages={adminPages}
        person={person}
        teams={teams}
        signOut={signOut}
        logo={logo}
      />
    )
  }

  const company = (c: Company) => {
    const open = path.startsWith(`/app/competitors/${c.id}/`)
    return (
      <li key={c.id}>
        <Link
          href={companyHref(c.id)}
          className={cn(
            'flex min-h-11 items-center gap-3 ps-8 pe-3 text-sm text-foreground',
            'focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-foreground',
            open && 'font-semibold'
          )}
        >
          {/* We are solid and competitors are outlined (ui-contract §4). */}
          <span
            aria-hidden="true"
            className={cn(
              'size-3 shrink-0 rounded-full border-2 border-foreground',
              c.isOwn && 'bg-foreground'
            )}
          />
          <bdi className="min-w-0 break-words">{c.name}</bdi>
        </Link>
        {open ? (
          <ul>
            {tabsFor(canAnalyse).map((tab) => (
              <li key={tab}>
                <Item
                  href={companyHref(c.id, tab)}
                  current={currentFor(path, companyHref(c.id, tab))}
                  className="ps-11"
                >
                  {t(`tabs.${tab}`)}
                </Item>
              </li>
            ))}
          </ul>
        ) : null}
      </li>
    )
  }
  const own = companies.filter((c) => c.isOwn)
  const followed = companies.filter((c) => !c.isOwn)

  const list = (
    <>
      <nav aria-label={t('main')} className="flex flex-col gap-1 py-5">
        {isFieldSupervisor ? (
          <Item href="/app/my-area" current={currentFor(path, '/app/my-area')}>
            <Icon name="pin" />
            {t('myArea')}
          </Item>
        ) : null}
        {canAnalyse ? (
          <>
            <Item href="/app" current={path === '/app' ? 'page' : undefined}>
              <Icon name="home" />
              {t('dashboard')}
            </Item>
            {/* A company's own pages are marked further down, under its name. */}
            <Item
              href="/app/competitors"
              current={
                path === '/app/competitors/price-changes'
                  ? 'true'
                  : path === '/app/competitors'
                    ? 'page'
                    : undefined
              }
            >
              <Icon name="eye" />
              {t('competitors')}
            </Item>
            <Item href="/app/comparison" current={currentFor(path, '/app/comparison')}>
              <Icon name="compare" />
              {t('comparison')}
            </Item>
          </>
        ) : null}
        {own.length ? (
          <>
            <h2 className="mt-5 ps-8 text-sm font-semibold">{t('ourCompany')}</h2>
            <ul>{own.map(company)}</ul>
          </>
        ) : null}
        {followed.length ? (
          <>
            <h2 className="mt-5 ps-8 text-sm font-semibold">{t('youFollow')}</h2>
            <ul>{followed.map(company)}</ul>
          </>
        ) : null}
        {adminPages.length ? (
          <>
            <h2 className="mt-5 ps-8 text-sm font-semibold">{t('administration')}</h2>
            <ul>
              {adminPages.map((page) => (
                <li key={page}>
                  <Item href={`/app/admin/${page}`} current={undefined}>
                    <Icon name={ADMIN_ICONS[page]} />
                    {t(`admin.${page}`)}
                  </Item>
                </li>
              ))}
            </ul>
          </>
        ) : null}
      </nav>
      {signOut ? (
        <form action={signOut} className="mt-auto">
          <button
            type="submit"
            className="flex min-h-11 w-full items-center px-8 text-sm text-foreground underline underline-offset-4 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-foreground"
          >
            {t('signOut')}
          </button>
        </form>
      ) : (
        <div className="mt-auto" />
      )}
      <Link
        href={path}
        locale={other}
        lang={other}
        className="inline-flex min-h-11 items-center px-8 py-3 text-sm text-foreground underline underline-offset-4"
      >
        {t('otherLanguage')}
      </Link>
    </>
  )

  return (
    <>
      <header className="flex items-stretch justify-between bg-muted lg:hidden">
        <Link href="/app" aria-label={t('home')} className="block bg-logo-tile px-4 py-3">
          {logo.phone}
        </Link>
        {/* A new page closes the menu: the key makes it a new element. */}
        <details key={path} className="group">
          <summary className="flex h-full min-w-22 cursor-pointer list-none items-center justify-center gap-2 px-4 text-sm">
            <Icon name="menu" />
            {t('menu')}
          </summary>
          <div className="absolute inset-x-0 z-10 flex flex-col border-b border-input bg-muted">
            {list}
          </div>
        </details>
      </header>
      <div className="bg-muted px-4 pb-3 lg:hidden">
        <TeamSwitch {...teams} on="panel" />
      </div>
      <div className="hidden w-62 shrink-0 bg-muted lg:block">
        <div className="sticky top-0 flex h-dvh flex-col overflow-y-auto">
          <Link href="/app" aria-label={t('home')} className="block bg-logo-tile px-8 py-6">
            {logo.rail}
          </Link>
          <div className="px-3 pt-4">
            <TeamSwitch {...teams} on="panel" />
          </div>
          {list}
        </div>
      </div>
    </>
  )
}

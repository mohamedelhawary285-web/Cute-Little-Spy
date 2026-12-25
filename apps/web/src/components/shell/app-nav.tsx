'use client'

import { useLocale, useTranslations } from 'next-intl'
import type { ReactNode } from 'react'

import { Icon } from '@/components/ui/icon'
import { Link, usePathname } from '@/i18n/navigation'
import { companyHref, tabsFor, type Company } from '@/lib/records/types'
import { cn } from '@/lib/utils'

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
  logo
}: {
  companies: Company[]
  /** False for a Field Supervisor, who has no dashboard, comparison or campaigns (D66). */
  canAnalyse: boolean
  /** Drawn by the server layout, so the logo sends no script (ui-contract §5). */
  logo: { phone: ReactNode; rail: ReactNode }
}) {
  const t = useTranslations('Shell')
  const path = usePathname()
  const locale = useLocale()
  const other = locale === 'ar' ? 'en' : 'ar'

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
      </nav>
      <Link
        href={path}
        locale={other}
        lang={other}
        className="mt-auto inline-flex min-h-11 items-center px-8 py-3 text-sm text-foreground underline underline-offset-4"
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
      <div className="hidden w-62 shrink-0 bg-muted lg:block">
        <div className="sticky top-0 flex h-dvh flex-col overflow-y-auto">
          <Link href="/app" aria-label={t('home')} className="block bg-logo-tile px-8 py-6">
            {logo.rail}
          </Link>
          {list}
        </div>
      </div>
    </>
  )
}

import { cleanup, render, screen, within } from '@testing-library/react'
import { NextIntlClientProvider } from 'next-intl'
import type { ComponentProps, ReactNode } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { AppNav } from '@/components/shell/app-nav'
import en from '../../../../messages/en.json'
import { CompanyHeader } from '../company-header'

const place = vi.hoisted(() => ({ path: '' }))
vi.mock('@/i18n/navigation', () => ({
  Link: (props: ComponentProps<'a'>) => <a {...props} />,
  usePathname: () => place.path
}))

const OWN = { id: 'own', name: 'Dune Coffee', isOwn: true }
const NAJD = { id: 'najd', name: 'Najd Roasters', isOwn: false }
const PALM = { id: 'palm', name: 'Palm Street Cafe', isOwn: false }
const LOGO = { phone: null, rail: null }
const show = (ui: ReactNode) =>
  render(
    <NextIntlClientProvider locale="en" messages={en}>
      {ui}
    </NextIntlClientProvider>
  )

afterEach(cleanup)

describe('CompanyHeader', () => {
  it('names the company and marks the open tab', () => {
    place.path = '/app/competitors/najd/products'
    show(<CompanyHeader company={NAJD} companies={[OWN, NAJD, PALM]} canAnalyse />)
    const tabs = screen.getByRole('navigation', { name: 'Najd Roasters' })
    const tab = within(tabs).getByRole('link', { name: 'Products and prices' })
    expect(tab).toHaveAttribute('href', '/app/competitors/najd/products')
    expect(tab).toHaveAttribute('aria-current', 'page')
  })

  it('keeps the tab open on a page inside it', () => {
    place.path = '/app/competitors/najd/products/p1'
    show(<CompanyHeader company={NAJD} companies={[NAJD]} canAnalyse />)
    expect(screen.getByRole('link', { name: 'Products and prices' })).toHaveAttribute(
      'aria-current',
      'true'
    )
  })

  it('switches to any other company, ours included', () => {
    place.path = '/app/competitors/najd/products'
    show(<CompanyHeader company={NAJD} companies={[OWN, NAJD, PALM]} canAnalyse />)
    const switcher = screen.getByText('Najd Roasters').closest('details')!
    const links = [...switcher.querySelectorAll('a')].map((a) => [
      a.textContent,
      a.getAttribute('href')
    ])
    expect(links).toEqual([
      ['Dune Coffee', '/app/competitors/own/products'],
      ['Palm Street Cafe', '/app/competitors/palm/products']
    ])
  })

  it('has no campaigns tab for a Field Supervisor', () => {
    show(<CompanyHeader company={NAJD} companies={[NAJD]} canAnalyse />)
    expect(screen.getByRole('link', { name: 'Campaigns' })).toBeInTheDocument()
    cleanup()
    place.path = '/app/competitors/najd/products'
    show(<CompanyHeader company={NAJD} companies={[NAJD]} canAnalyse={false} />)
    expect(screen.queryByRole('link', { name: 'Campaigns' })).toBeNull()
    cleanup()
    show(<AppNav companies={[NAJD]} canAnalyse={false} logo={LOGO} />)
    expect(screen.getAllByRole('link', { name: 'Branches' })).not.toHaveLength(0)
    expect(screen.queryByRole('link', { name: 'Campaigns' })).toBeNull()
  })

  it('offers no switch when there is nothing to switch to', () => {
    show(<CompanyHeader company={NAJD} companies={[NAJD]} canAnalyse />)
    expect(screen.getByText('Najd Roasters').closest('details')).toBeNull()
  })
})

describe('AppNav', () => {
  it('lists our company apart from the ones we follow, and opens the current one', () => {
    place.path = '/app/competitors/najd/products'
    show(<AppNav companies={[OWN, NAJD, PALM]} canAnalyse logo={LOGO} />)
    const nav = screen.getAllByRole('navigation', { name: 'Main' })[0]!
    expect(within(nav).getByRole('heading', { name: 'You follow' })).toBeInTheDocument()
    expect(within(nav).getByRole('link', { name: 'Dune Coffee' })).toBeInTheDocument()
    expect(within(nav).getAllByRole('link', { name: 'Products and prices' })).toHaveLength(1)
    expect(within(nav).getByRole('link', { name: 'Products and prices' })).toHaveAttribute(
      'aria-current',
      'page'
    )
  })

  it('marks the dashboard only on the dashboard', () => {
    place.path = '/app/comparison'
    show(<AppNav companies={[]} canAnalyse logo={LOGO} />)
    const nav = screen.getAllByRole('navigation', { name: 'Main' })[0]!
    expect(within(nav).getByRole('link', { name: 'Dashboard' })).not.toHaveAttribute('aria-current')
    expect(within(nav).getByRole('link', { name: 'Comparison' })).toHaveAttribute(
      'aria-current',
      'page'
    )
    expect(within(nav).queryByRole('heading', { name: 'You follow' })).toBeNull()
  })
})

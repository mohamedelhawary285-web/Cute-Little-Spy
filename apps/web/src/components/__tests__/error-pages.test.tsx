import { cleanup, render, screen } from '@testing-library/react'
import { NextIntlClientProvider } from 'next-intl'
import { afterEach, describe, expect, it, vi } from 'vitest'

import AppError from '../../../app/[locale]/app/error'
import LocaleError from '../../../app/[locale]/error'
import GlobalError from '../../../app/global-error'
import ar from '../../../messages/ar.json'
import en from '../../../messages/en.json'

vi.mock('@/components/account/other-language', () => ({ OtherLanguage: () => null }))

afterEach(cleanup)

const fromServer = Object.assign(new Error('relation "prices" does not exist'), { digest: '4711' })

describe.each([
  ['in the app', AppError],
  ['on an account page', LocaleError]
])('the error page %s', (_, Page) => {
  it.each([
    ['en' as const, en],
    ['ar' as const, ar]
  ])('says what happened, what to do and the code, in %s', (locale, messages) => {
    render(
      <NextIntlClientProvider locale={locale} messages={messages}>
        <Page error={fromServer} />
      </NextIntlClientProvider>
    )
    const words = messages.Records.page
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(words.failed)
    expect(screen.getByRole('alert')).toHaveTextContent(words.failedText)
    expect(screen.getByRole('button', { name: words.again })).toBeInTheDocument()
    expect(screen.getByText('4711')).toBeInTheDocument()
    expect(document.body).not.toHaveTextContent('prices')
  })

  it('shows no code for an error of the browser, which the server never saw', () => {
    render(
      <NextIntlClientProvider locale="en" messages={en}>
        <Page error={new TypeError('x is undefined')} />
      </NextIntlClientProvider>
    )
    expect(document.body).not.toHaveTextContent('Error code')
    expect(document.body).not.toHaveTextContent('undefined')
  })
})

it('the last resort speaks both languages without any of the texts loaded', () => {
  // React warns that <html> is inside a <div>; only here, not in the app.
  vi.spyOn(console, 'error').mockImplementation(() => {})
  render(<GlobalError error={fromServer} />)
  expect(screen.getByRole('alert')).toHaveTextContent('This page did not load')
  expect(screen.getByRole('alert')).toHaveTextContent(ar.Records.page.failed)
  expect(screen.getByRole('button')).toHaveTextContent('Load again')
  expect(screen.getByText('4711')).toBeInTheDocument()
})

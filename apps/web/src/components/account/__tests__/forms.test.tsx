import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { NextIntlClientProvider, useLocale } from 'next-intl'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ar from '../../../../messages/ar.json'
import en from '../../../../messages/en.json'
import { ForgotPasswordForm } from '../forgot-password-form'
import { ResetPasswordForm } from '../reset-password-form'
import { SignInForm } from '../sign-in-form'

/**
 * The account forms (spec 002 T014; FR-003, FR-007 to FR-009). The words are
 * those of the approved design (checklists/design-approvals.md, T012), so a
 * changed text is a deliberate change here too.
 */

const actions = vi.hoisted(() => ({
  signIn: vi.fn(),
  requestLink: vi.fn(),
  setPassword: vi.fn()
}))
vi.mock('@/lib/account/actions', () => actions)
// The locale-aware link, which cannot load outside Next: it adds the language.
vi.mock('@/i18n/navigation', () => ({
  Link: ({ href, ...rest }: { href: string }) => <a href={`/${useLocale()}${href}`} {...rest} />
}))

beforeEach(() => {
  for (const action of Object.values(actions)) action.mockReset()
})
afterEach(cleanup)

const WORDS = {
  en: {
    dir: 'ltr',
    messages: en,
    email: 'Email',
    password: 'Password',
    newPassword: 'New password',
    signIn: 'Sign in',
    link: 'Email me a link instead',
    forgot: 'Forgot your password?',
    show: 'Show',
    send: 'Send the link',
    save: 'Save password',
    sent: 'Check your email',
    sentText:
      'If sara@dune.example has an account, a link is on its way. It works once, for one hour.',
    rule: 'At least 10 characters, with letters and digits.',
    credentials: 'The email or password is not right.',
    emailEmpty: 'Enter your email.',
    unavailable:
      'Sign-in is not working right now. Your password was not checked. Try again in a few minutes.',
    short: 'Use at least 10 characters. This has 7.',
    one: 'Use at least 10 characters. This has 1.',
    letter: 'Add at least one letter.',
    digit: 'Add at least one digit.',
    leaked: 'This password has appeared in a data leak. Choose another.',
    others: 'This signs you out on your other devices.'
  },
  ar: {
    dir: 'rtl',
    messages: ar,
    email: 'البريد الإلكتروني',
    password: 'كلمة المرور',
    newPassword: 'كلمة المرور الجديدة',
    signIn: 'تسجيل الدخول',
    link: 'أرسل لي رابطًا بدلًا من ذلك',
    forgot: 'نسيت كلمة المرور؟',
    show: 'إظهار',
    send: 'أرسل الرابط',
    save: 'احفظ كلمة المرور',
    sent: 'تحقق من بريدك الإلكتروني',
    sentText:
      'إذا كان لدى sara@dune.example حساب، فالرابط في طريقه إليك. يعمل مرة واحدة ولمدة ساعة.',
    rule: '10 أحرف على الأقل، تتضمن حروفًا وأرقامًا.',
    credentials: 'البريد الإلكتروني أو كلمة المرور غير صحيحة.',
    emailEmpty: 'أدخل بريدك الإلكتروني.',
    unavailable:
      'تسجيل الدخول لا يعمل الآن. لم يجرِ التحقق من كلمة المرور. حاول مجددًا بعد بضع دقائق.',
    short: 'استخدم 10 أحرف على الأقل. هذه 7 أحرف.',
    one: 'استخدم 10 أحرف على الأقل. هذه حرف واحد.',
    letter: 'أضف حرفًا واحدًا على الأقل.',
    digit: 'أضف رقمًا واحدًا على الأقل.',
    leaked: 'ظهرت كلمة المرور هذه في تسريب بيانات. اختر غيرها.',
    others: 'سيؤدي هذا إلى تسجيل خروجك من أجهزتك الأخرى.'
  }
} as const

describe.each(['en', 'ar'] as const)('in %s', (locale) => {
  const t = WORDS[locale]
  const show = (ui: ReactNode) =>
    render(
      <NextIntlClientProvider locale={locale} messages={t.messages} timeZone="Asia/Riyadh">
        <div dir={t.dir} lang={locale}>
          {ui}
        </div>
      </NextIntlClientProvider>
    )
  const field = (name: string) => screen.getByLabelText<HTMLInputElement>(name)
  const type = (name: string, value: string) => fireEvent.change(field(name), { target: { value } })
  const press = (name: string) => fireEvent.click(screen.getByRole('button', { name }))
  const sent = (action: { mock: { calls: unknown[][] } }) =>
    Object.fromEntries(action.mock.calls[0]![0] as FormData)

  describe('SignInForm', () => {
    it('labels both fields and helps the browser fill them in', () => {
      show(<SignInForm />)
      expect(field(t.email)).toHaveAttribute('type', 'email')
      expect(field(t.email)).toHaveAttribute('autocomplete', 'username')
      // An address reads left to right in both languages.
      expect(field(t.email)).toHaveAttribute('dir', 'ltr')
      expect(field(t.password)).toHaveAttribute('type', 'password')
      expect(field(t.password)).toHaveAttribute('autocomplete', 'current-password')
      expect(screen.getByRole('link', { name: t.forgot })).toHaveAttribute(
        'href',
        `/${locale}/forgot-password`
      )
      expect(screen.queryByRole('alert')).toBeNull()
    })

    it('sends the fields and the page to go back to', async () => {
      actions.signIn.mockResolvedValue({})
      show(<SignInForm next={`/${locale}/app/comparison`} />)
      type(t.email, 'sara@dune.example')
      type(t.password, 'coffee-2026-beans')
      press(t.signIn)
      await waitFor(() => expect(actions.signIn).toHaveBeenCalledTimes(1))
      expect(sent(actions.signIn)).toMatchObject({
        email: 'sara@dune.example',
        password: 'coffee-2026-beans',
        next: `/${locale}/app/comparison`
      })
    })

    it('announces a refusal, marks both fields and keeps the email', async () => {
      actions.signIn.mockResolvedValue({ problem: 'credentials' })
      show(<SignInForm />)
      type(t.email, 'sara@dune.example')
      type(t.password, 'wrong')
      press(t.signIn)
      expect(await screen.findByRole('alert')).toHaveTextContent(t.credentials)
      // Which of the two was wrong is not known, and not said.
      expect(field(t.email)).toHaveAttribute('aria-invalid', 'true')
      expect(field(t.password)).toHaveAttribute('aria-invalid', 'true')
      expect(field(t.email)).toHaveAccessibleDescription(t.credentials)
      expect(field(t.email)).toHaveValue('sara@dune.example')
    })

    it('says that the password was not checked when sign-in is down', async () => {
      actions.signIn.mockResolvedValue({ problem: 'unavailable' })
      show(<SignInForm />)
      type(t.email, 'sara@dune.example')
      type(t.password, 'x')
      press(t.signIn)
      expect(await screen.findByRole('alert')).toHaveTextContent(t.unavailable)
      expect(field(t.password)).not.toHaveAttribute('aria-invalid', 'true')
    })

    it('says when to try again, in minutes and as a time', async () => {
      const retryAt = new Date(Date.now() + 24 * 60_000 - 5_000)
      actions.signIn.mockResolvedValue({ problem: 'tooMany', retryAt: retryAt.toISOString() })
      show(<SignInForm />)
      type(t.email, 'sara@dune.example')
      type(t.password, 'x')
      press(t.signIn)
      const alert = await screen.findByRole('alert')
      expect(alert).toHaveTextContent('24')
      const minutes = String(retryAt.getUTCMinutes()).padStart(2, '0')
      expect(alert.textContent).toMatch(new RegExp(`\\d{1,2}:${minutes}`))
    })

    it('sends one request at a time, and drops an old refusal when typing', async () => {
      let finish: (state: object) => void = () => {}
      actions.signIn.mockReturnValue(new Promise((resolve) => (finish = resolve)))
      show(<SignInForm />)
      type(t.email, 'sara@dune.example')
      type(t.password, 'wrong')
      const button = screen.getByRole('button', { name: t.signIn })
      fireEvent.click(button)
      fireEvent.click(button)
      press(t.link)
      await waitFor(() => expect(button).toHaveAttribute('aria-disabled', 'true'))
      // Each one would count towards the visitor's tries.
      expect(actions.signIn).toHaveBeenCalledTimes(1)
      expect(actions.requestLink).not.toHaveBeenCalled()
      finish({ problem: 'credentials' })
      expect(await screen.findByRole('alert')).toHaveTextContent(t.credentials)
      type(t.password, 'coffee-2026-beans')
      expect(screen.queryByRole('alert')).toBeNull()
      expect(field(t.password)).not.toHaveAttribute('aria-invalid')
    })

    it('shows and hides the password without sending the form', () => {
      show(<SignInForm />)
      type(t.password, 'coffee-2026-beans')
      const button = screen.getByRole('button', { name: new RegExp(`^${t.show}`) })
      expect(button).toHaveAttribute('type', 'button')
      fireEvent.click(button)
      expect(field(t.password)).toHaveAttribute('type', 'text')
      expect(field(t.password)).toHaveValue('coffee-2026-beans')
      fireEvent.click(button)
      expect(field(t.password)).toHaveAttribute('type', 'password')
      expect(actions.signIn).not.toHaveBeenCalled()
    })

    it('emails a link instead, with the address already typed', async () => {
      actions.requestLink.mockResolvedValue({ sent: 'sara@dune.example' })
      show(<SignInForm />)
      type(t.email, 'sara@dune.example')
      press(t.link)
      expect(await screen.findByRole('heading', { name: t.sent })).toBeVisible()
      expect(sent(actions.requestLink)).toMatchObject({
        kind: 'signIn',
        email: 'sara@dune.example'
      })
      expect(actions.signIn).not.toHaveBeenCalled()
    })
  })

  describe('ForgotPasswordForm', () => {
    it('asks for a password link and says the same for every address', async () => {
      actions.requestLink.mockResolvedValue({ sent: 'sara@dune.example' })
      show(<ForgotPasswordForm />)
      type(t.email, 'sara@dune.example')
      press(t.send)
      expect(await screen.findByRole('heading', { name: t.sent })).toBeVisible()
      expect(screen.getByText('sara@dune.example')).toBeVisible()
      // "If … has an account": it never claims that a link was sent.
      expect(screen.getByText('sara@dune.example').parentElement).toHaveTextContent(t.sentText)
      expect(sent(actions.requestLink)).toMatchObject({
        kind: 'password',
        email: 'sara@dune.example'
      })
    })

    it('names an empty field', async () => {
      actions.requestLink.mockResolvedValue({ problem: 'emailEmpty' })
      show(<ForgotPasswordForm />)
      press(t.send)
      expect(await screen.findByRole('alert')).toHaveTextContent(t.emailEmpty)
      expect(field(t.email)).toHaveAttribute('aria-invalid', 'true')
    })
  })

  describe('ResetPasswordForm', () => {
    it('shows the rule and the effect before anything is sent', () => {
      const { container } = show(<ResetPasswordForm />)
      expect(within(container).getByText(t.rule)).toBeVisible()
      expect(within(container).getByText(t.others)).toBeVisible()
      expect(field(t.newPassword)).toHaveAttribute('autocomplete', 'new-password')
      expect(field(t.newPassword)).toHaveAccessibleDescription(t.rule)
      expect(actions.setPassword).not.toHaveBeenCalled()
    })

    it.each([
      [{ problem: 'short', length: 7 }, t.short],
      [{ problem: 'digit' }, t.digit],
      [{ problem: 'leaked' }, t.leaked]
    ])('says what to change for %j', async (state, text) => {
      actions.setPassword.mockResolvedValue(state)
      show(<ResetPasswordForm />)
      type(t.newPassword, 'beans-7')
      press(t.save)
      expect(await screen.findByRole('alert')).toHaveTextContent(text)
      expect(field(t.newPassword)).toHaveAttribute('aria-invalid', 'true')
      // The rule stays in sight beside the refusal.
      expect(screen.getByText(t.rule)).toBeVisible()
    })

    it('says in red what is missing while typing, until the rule is met', () => {
      show(<ResetPasswordForm />)
      for (const [value, text] of [
        ['b', t.one],
        ['beans-7', t.short],
        ['1234567890', t.letter],
        ['fresh-beans', t.digit]
      ] as const) {
        type(t.newPassword, value)
        expect(screen.getByText(text).parentElement).toHaveClass('text-field-error')
        expect(field(t.newPassword)).toHaveAccessibleDescription(`${t.rule} ${text}`)
      }
      // Not announced on every key.
      expect(screen.queryByRole('alert')).toBeNull()
      type(t.newPassword, 'fresh-beans-2027')
      expect(screen.queryByText(t.digit)).toBeNull()
      type(t.newPassword, '')
      expect(field(t.newPassword)).toHaveAccessibleDescription(t.rule)
      expect(actions.setPassword).not.toHaveBeenCalled()
    })

    it('shows the password on request', () => {
      show(<ResetPasswordForm />)
      type(t.newPassword, 'fresh-beans-2027')
      fireEvent.click(screen.getByRole('button', { name: new RegExp(`^${t.show}`) }))
      expect(field(t.newPassword)).toHaveAttribute('type', 'text')
      expect(actions.setPassword).not.toHaveBeenCalled()
    })
  })
})

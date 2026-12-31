import { setRequestLocale } from 'next-intl/server'

/**
 * Account pages (spec 002 T010): no app navigation, no tenant data, no shell.
 *
 * The `(account)` route group keeps sign-in, password, tenant-choice and
 * invitation pages out of `app/layout.tsx`, which loads the signed-in
 * navigation and record data. The cache and referrer headers for these pages
 * are set in `proxy.ts`, on every response including redirects and actions.
 */
export default async function AccountLayout({ children, params }: LayoutProps<'/[locale]'>) {
  const { locale } = await params
  setRequestLocale(locale)
  return <>{children}</>
}

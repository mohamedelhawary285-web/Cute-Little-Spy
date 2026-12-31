import { setRequestLocale } from 'next-intl/server'

import { redirect } from '@/i18n/navigation'
import { getServerApiContext } from '@/lib/auth/server'

/**
 * The start page has no page of its own (spec 002 T028; FR-012): a signed-in
 * person goes through `/enter` (which chooses the team), everyone else to
 * sign-in.
 */
export default async function HomePage({ params }: PageProps<'/[locale]'>) {
  const { locale } = await params
  setRequestLocale(locale)
  redirect({ href: (await getServerApiContext()) ? '/enter' : '/sign-in', locale })
}

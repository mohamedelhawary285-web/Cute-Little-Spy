import { createNavigation } from 'next-intl/navigation'
import { createElement, type ComponentProps } from 'react'

import { routing } from './routing'

/**
 * Locale-aware wrappers around the Next.js navigation APIs. Use these instead
 * of the raw ones so that the active locale is always part of the URL.
 */
const navigation = createNavigation(routing)
export const { redirect, usePathname, useRouter, getPathname } = navigation

/**
 * Does not prefetch. Every page is built for its reader on each visit, so a
 * prefetch saves nothing, and it asks the API who the reader is once for every
 * link in view: with 20 competitors that met the limit of 600 requests a minute.
 */
export function Link(props: ComponentProps<typeof navigation.Link>) {
  return createElement(navigation.Link, { prefetch: false, ...props })
}

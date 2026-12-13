import { createNavigation } from 'next-intl/navigation'

import { routing } from './routing'

/**
 * Locale-aware wrappers around the Next.js navigation APIs. Use these instead
 * of the raw ones so that the active locale is always part of the URL.
 */
export const { Link, redirect, usePathname, useRouter, getPathname } = createNavigation(routing)

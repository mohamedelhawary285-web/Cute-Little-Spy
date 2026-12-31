'use client'

import { useTranslations } from 'next-intl'

/**
 * What the error pages share. "Load again" asks the server for the whole page,
 * as every failed read does. Next.js's own `retry` keeps the scripts the browser
 * has, so it could never recover a page that was open while a new version was
 * put online.
 */
export const loadAgain = () => window.location.reload()

/** The code that finds this fault in the server's log; an error in the browser has none. */
export const codeOf = (error: unknown): string | null =>
  error instanceof Error && 'digest' in error ? String(error.digest) : null

export function ErrorCode({ error }: { error: unknown }) {
  const t = useTranslations('Records.page')
  const digest = codeOf(error)
  if (!digest) return null
  return (
    <p className="text-sm text-muted-foreground">
      {t.rich('code', { code: () => <bdi className="font-mono select-all">{digest}</bdi> })}
    </p>
  )
}

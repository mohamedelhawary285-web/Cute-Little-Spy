import { Link } from '@/i18n/navigation'
import { cn } from '@/lib/utils'

type KpiTileTone = 'default' | 'muted'

export type KpiTileProps = {
  label: string
  value: string | null
  emptyText: string
  href?: string
  openLabel?: string
  note?: string | null
  tone?: KpiTileTone
}

/**
 * KPI tile for the executive dashboard (ui-contract §5, FR-013/FR-015).
 *
 * `value: null` renders the named empty state, never `0` and never a bare dash.
 * `0` (passed as a formatted string) renders as zero. Tile 8 uses this same
 * component as a navigation affordance with no count (`value` stays null but
 * `href`/`openLabel`/`note` explain the action).
 */
export function KpiTile({ label, value, emptyText, href, openLabel, note, tone = 'default' }: KpiTileProps) {
  const body = (
    <div
      className={cn(
        'flex h-full min-h-32 flex-col justify-between gap-sm rounded-lg border bg-card p-md',
        href && 'transition-colors hover:border-primary/60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary',
        tone === 'muted' && 'bg-muted/40'
      )}
    >
      <div className="flex flex-col gap-xs">
        <p className="text-sm text-muted-foreground">{label}</p>
        {value === null ? (
          <p className="text-sm text-foreground">{emptyText}</p>
        ) : (
          <p className="text-2xl font-semibold tabular-nums tracking-tight">{value}</p>
        )}
      </div>
      {note ? <p className="text-xs text-muted-foreground">{note}</p> : null}
      {href && openLabel ? <p className="text-xs font-medium text-primary">{openLabel}</p> : null}
    </div>
  )

  if (href) {
    return (
      <Link href={href} className="block h-full rounded-lg" aria-label={`${label}: ${openLabel ?? ''}`.trim()}>
        {body}
      </Link>
    )
  }

  return <article aria-label={label}>{body}</article>
}

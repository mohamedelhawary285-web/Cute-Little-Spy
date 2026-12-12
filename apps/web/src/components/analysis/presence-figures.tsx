/**
 * Presence figures (ui-contract §4's presence half): a COUNT per company —
 * there is no geometry on this screen, the locations map is R2 (FR-009).
 */

export type PresenceRow = {
  id: string
  name: string
  isOwn: boolean
  locations: number | null
}

export function PresenceFigures({
  rows,
  heading,
  emptyText,
  locale
}: {
  rows: PresenceRow[]
  heading: string
  emptyText: string
  locale: string
}) {
  const ordered = [...rows].sort(
    (a, b) => Number(b.isOwn) - Number(a.isOwn) || a.name.localeCompare(b.name)
  )

  const anyKnown = ordered.some((row) => row.locations !== null)

  return (
    <section aria-labelledby="presence-heading" className="flex flex-col gap-sm">
      <h2 id="presence-heading" className="text-lg font-semibold tracking-tight">
        {heading}
      </h2>

      {!anyKnown ? (
        <p className="text-sm text-muted-foreground">{emptyText}</p>
      ) : (
        <ul className="flex flex-wrap gap-md">
          {ordered.map((row) => (
            <li
              key={row.id}
              className="rounded-lg border bg-card px-md py-sm text-sm"
            >
              <span className="font-medium">{row.name}</span>
              <span className="ms-sm tabular-nums text-muted-foreground">
                {row.locations === null
                  ? '—'
                  : new Intl.NumberFormat(locale).format(row.locations)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/**
 * The price figures (ui-contract §6's price half): min, average, max and
 * index per company, in each row's own currency — never a pre-converted
 * column — with the unconvertible count named rather than silently dropped
 * (FR-006).
 *
 * Amounts go through `Intl.NumberFormat` with the active locale (FR-034):
 * never string concatenation, never a hand-rolled decimal. The locale is a
 * prop so the component stays presentational and testable.
 */

export type PriceRow = {
  id: string
  name: string
  isOwn: boolean
  min: number | null
  avg: number | null
  max: number | null
  index: number | null
  currency: string
  /** ui-contract §6: the approved records behind this figure, already
   * translated by the page (the component formats no plural itself). */
  recordsText?: string | null
}

export type PriceFiguresLabels = {
  heading: string
  company: string
  min: string
  avg: string
  max: string
  index: string
  unconvertible: string | null
}

function formatAmount(locale: string, value: number, currency: string): string {
  return new Intl.NumberFormat(locale, {
    style: 'currency',
    currency,
    maximumFractionDigits: 2
  }).format(value)
}

function formatNumber(locale: string, value: number): string {
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 1 }).format(value)
}

export function PriceFigures({
  rows,
  labels,
  locale
}: {
  rows: PriceRow[]
  labels: PriceFiguresLabels
  locale: string
}) {
  const ordered = [...rows].sort(
    (a, b) => Number(b.isOwn) - Number(a.isOwn) || a.name.localeCompare(b.name)
  )

  return (
    <section aria-labelledby="prices-heading" className="flex flex-col gap-sm">
      <h2 id="prices-heading" className="text-lg font-semibold tracking-tight">
        {labels.heading}
      </h2>

      {labels.unconvertible ? (
        <p className="text-sm text-muted-foreground" role="note">
          {labels.unconvertible}
        </p>
      ) : null}

      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="bg-card">
              <th scope="col" className="px-md py-sm text-start font-medium">
                {labels.company}
              </th>
              <th scope="col" className="px-md py-sm text-end font-medium">
                {labels.min}
              </th>
              <th scope="col" className="px-md py-sm text-end font-medium">
                {labels.avg}
              </th>
              <th scope="col" className="px-md py-sm text-end font-medium">
                {labels.max}
              </th>
              <th scope="col" className="px-md py-sm text-end font-medium">
                {labels.index}
              </th>
            </tr>
          </thead>
          <tbody>
            {ordered.map((row) => (
              <tr key={row.id} className="border-t">
                <th scope="row" className="px-md py-sm text-start font-normal">
                  <span className="flex flex-col">
                    <span>{row.name}</span>
                    {row.recordsText ? (
                      <span className="text-xs font-normal text-muted-foreground">
                        {row.recordsText}
                      </span>
                    ) : null}
                  </span>
                </th>
                <td className="px-md py-sm text-end tabular-nums">
                  {row.min === null ? '—' : formatAmount(locale, row.min, row.currency)}
                </td>
                <td className="px-md py-sm text-end tabular-nums">
                  {row.avg === null ? '—' : formatAmount(locale, row.avg, row.currency)}
                </td>
                <td className="px-md py-sm text-end tabular-nums">
                  {row.max === null ? '—' : formatAmount(locale, row.max, row.currency)}
                </td>
                <td className="px-md py-sm text-end tabular-nums">
                  {row.index === null ? '—' : formatNumber(locale, row.index)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

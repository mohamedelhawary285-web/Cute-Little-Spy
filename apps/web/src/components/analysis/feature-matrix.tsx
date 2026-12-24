import { cn } from '@/lib/utils'

/**
 * The feature matrix (ui-contract §4): rows are features, columns are
 * companies, our company first and visually distinguished (FR-003).
 *
 * The three cell states are distinct on THREE carriers, never colour alone
 * (FR-003, US9 scenario 2): a glyph shape, a word, and a token colour — so
 * the distinction survives a screen reader, a colour-vision deficiency and
 * either theme. The test that holds this line is
 * `__tests__/feature-matrix.test.tsx`.
 *
 * Presentational by design: every string arrives translated as a prop, so
 * the component carries no i18n lookup and renders identically in EN and AR
 * — the page owns the language, this owns the semantics.
 *
 * Logical properties only (`ms-*`, `me-*`, `start`, `end`): the matrix
 * column order follows the reading direction (FR-036). At many competitors
 * the table scrolls horizontally with the feature column and our company's
 * column pinned in the reading direction (ui-contract §4).
 */

export type MatrixCellValue = 'holds' | 'does_not_hold' | 'not_known'
export type MatrixOwnPosition = 'leads' | 'lags' | 'level'

export type MatrixCompany = {
  id: string
  name: string
  isOwn: boolean
}

export type MatrixFeature = {
  id: string
  /** Per company id. A missing key is not permitted by the contract; it renders `not_known`. */
  cells: Record<string, MatrixCellValue | undefined>
  /** Whether our company leads, lags or is level on this feature (FR-004). */
  ownPosition: MatrixOwnPosition | null
}

export type FeatureMatrixLabels = {
  feature: string
  ownCompany: string
  holds: string
  doesNotHold: string
  notKnown: string
  leads: string
  lags: string
  level: string
}

const CELL_GLYPH: Record<MatrixCellValue, string> = {
  holds: '✓',
  does_not_hold: '✕',
  not_known: '?'
}

const CELL_TEXT_CLASS: Record<MatrixCellValue, string> = {
  holds: 'text-primary',
  does_not_hold: 'text-destructive',
  not_known: 'text-muted-foreground'
}

function cellOf(feature: MatrixFeature, companyId: string): MatrixCellValue {
  const value = feature.cells[companyId]
  return value === 'holds' || value === 'does_not_hold' || value === 'not_known'
    ? value
    : 'not_known'
}

export function FeatureMatrix({
  companies,
  features,
  labels
}: {
  companies: MatrixCompany[]
  features: MatrixFeature[]
  labels: FeatureMatrixLabels
}) {
  // Our company first, the rest by name — one order for the header and every
  // row, so column N is the same company top to bottom.
  const ordered = [...companies].sort(
    (a, b) => Number(b.isOwn) - Number(a.isOwn) || a.name.localeCompare(b.name)
  )

  const cellLabel: Record<MatrixCellValue, string> = {
    holds: labels.holds,
    does_not_hold: labels.doesNotHold,
    not_known: labels.notKnown
  }

  const positionLabel: Record<MatrixOwnPosition, string> = {
    leads: labels.leads,
    lags: labels.lags,
    level: labels.level
  }

  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr className="bg-card">
            <th
              scope="col"
              className="sticky start-0 z-20 w-40 bg-card px-md py-sm text-start font-semibold"
            >
              {labels.feature}
            </th>
            {ordered.map((company) => (
              <th
                key={company.id}
                scope="col"
                className={cn(
                  'px-md py-sm text-start font-semibold',
                  company.isOwn && 'sticky start-40 z-10 bg-card border-s border-primary/40'
                )}
              >
                <span className="flex items-baseline gap-xs">
                  {company.name}
                  {/* Foreground on the tint, not primary on primary: the tint
                      still carries the accent and the text keeps its WCAG AA
                      contrast in both themes (axe measured 3.96:1 before). */}
                  {company.isOwn ? (
                    <span className="rounded-sm bg-primary/15 px-xs text-xs text-foreground">
                      {labels.ownCompany}
                    </span>
                  ) : null}
                </span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {features.map((feature) => (
            <tr key={feature.id} className="border-t">
              <th
                scope="row"
                className="sticky start-0 z-10 w-40 bg-background px-md py-sm text-start font-normal"
              >
                <span className="flex flex-col gap-xs">
                  <span>{feature.id}</span>
                  {feature.ownPosition ? (
                    <span className="text-xs text-muted-foreground">
                      {positionLabel[feature.ownPosition]}
                    </span>
                  ) : null}
                </span>
              </th>
              {ordered.map((company) => {
                const value = cellOf(feature, company.id)
                return (
                  <td
                    key={company.id}
                    className={cn(
                      'px-md py-sm',
                      company.isOwn &&
                        'sticky start-40 z-10 bg-background border-s border-primary/40'
                    )}
                  >
                    <span className={cn('inline-flex items-center gap-xs', CELL_TEXT_CLASS[value])}>
                      <span aria-hidden="true">{CELL_GLYPH[value]}</span>
                      <span>{cellLabel[value]}</span>
                    </span>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

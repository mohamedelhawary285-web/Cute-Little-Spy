/**
 * The snapshot state banner (ui-contract §3). The three states are three
 * RENDERINGS, never three error pages:
 *
 * - fresh: figures, with "as of <time>"
 * - stale: the SAME figures, the same "as of", plus a visible recomputing
 *   notice - figures are not dimmed or skeletoned away, they are still the
 *   best known values (FR-026)
 * - computing: "working this out for the first time" - only ever shown when
 *   there is no prior figure (FR-030)
 * - stale with a compute error: the notice is replaced by the failure notice
 *   carrying the error (FR-028)
 */

export type SnapshotBannerState = 'fresh' | 'stale' | 'computing' | 'stale_error'

export function SnapshotStateBanner({
  state,
  asOfText,
  recomputingText,
  computingText,
  errorText,
  retryText,
  retryHref
}: {
  state: SnapshotBannerState
  asOfText: string | null
  recomputingText: string | null
  computingText: string | null
  errorText: string | null
  retryText?: string | null
  retryHref?: string | null
}) {
  if (state === 'computing') {
    return (
      <p className="text-sm text-muted-foreground" role="status" aria-live="polite">
        {computingText}
      </p>
    )
  }

  return (
    <p className="text-sm text-muted-foreground" role="status" aria-live="polite">
      {asOfText}
      {state === 'stale' && recomputingText ? (
        // Foreground on a primary tint, not primary on primary: #0969da on the
        // 15% light-theme tint composites to #dae8f9 and measures 4.17:1, below
        // the 4.5:1 WCAG AA floor (axe flags it serious). The tint still carries
        // the accent; the text stays readable in both themes.
        <span className="ms-sm rounded-sm bg-primary/15 px-xs text-foreground">
          {recomputingText}
        </span>
      ) : null}
      {state === 'stale_error' && errorText ? (
        <span className="ms-sm text-destructive">{errorText}</span>
      ) : null}
      {state === 'stale_error' && retryText && retryHref ? (
        <a className="ms-sm underline underline-offset-2" href={retryHref}>
          {retryText}
        </a>
      ) : null}
    </p>
  )
}

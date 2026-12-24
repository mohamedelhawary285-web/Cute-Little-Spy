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
        // Foreground on the tint, not primary on primary, which axe measured below
        // 4.5:1. The tint carries the accent and the text stays readable.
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

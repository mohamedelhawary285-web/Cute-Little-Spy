import {
  LOGO_BODY,
  LOGO_EYES,
  LOGO_GLASSES,
  LOGO_HEIGHT,
  LOGO_SHINE,
  LOGO_WIDTH
} from './logo-artwork'
import { eyeTransform, type Look } from './logo-look'

/** Drawn at this width unless a class says otherwise. */
const WIDTH = 172

/**
 * The still LCCS logo (spec 015 FR-075, ui-contract §5). It is drawn on the
 * server and sends no script; the eyes that follow the mouse belong to the
 * sign-in page only. The width and height keep its place while the page loads.
 *
 * Pass `name={null}` where it is decoration, so a screen reader skips it. It
 * is never mirrored in Arabic. `look` poses the still eyes (spec 002 T012).
 */
export function Logo({
  name,
  look,
  className
}: {
  name: string | null
  look?: Look
  className?: string
}) {
  return (
    <svg
      viewBox={`0 0 ${LOGO_WIDTH} ${LOGO_HEIGHT}`}
      width={WIDTH}
      height={Math.round((WIDTH * LOGO_HEIGHT) / LOGO_WIDTH)}
      className={className}
      {...(name === null ? { 'aria-hidden': true } : { role: 'img', 'aria-label': name })}
    >
      {LOGO_GLASSES.map((shape) => (
        <path key={shape} d={shape} className="fill-logo-glass" />
      ))}
      {LOGO_EYES.map((shape, eye) => (
        <g key={shape} data-eye="" aria-hidden="true" transform={look && eyeTransform(eye, look)}>
          <path d={shape} fillRule="evenodd" className="fill-logo-ink" />
        </g>
      ))}
      <path d={LOGO_BODY} fillRule="evenodd" className="fill-logo-ink" />
      <path d={LOGO_SHINE} fillRule="evenodd" className="fill-logo-shine" />
    </svg>
  )
}

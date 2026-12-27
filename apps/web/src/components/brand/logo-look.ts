/**
 * Where an eye sits when it looks `x` across and `y` down, each from -1 to 1,
 * in the artwork's own units: at rest the eyes are right of and below the
 * middle of their glass. The reach is a little inside the glass's edge.
 */
const GLASSES = [
  { rest: [45, 50], reach: [95, 88] },
  { rest: [33, 41], reach: [78, 72] }
] as const

export type Look = readonly [x: number, y: number]

export function eyeTransform(eye: number, [x, y]: Look): string {
  const { rest, reach } = GLASSES[eye]!
  // A corner is further away than a side: keep the look inside the round glass.
  const far = Math.max(1, Math.hypot(x, y))
  const across = (x / far) * reach[0] - rest[0]
  const down = (y / far) * reach[1] - rest[1]
  return `translate(${across.toFixed(1)} ${down.toFixed(1)})`
}

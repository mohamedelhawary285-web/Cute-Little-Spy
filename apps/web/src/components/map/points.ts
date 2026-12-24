/** Grouping of map markers that would cover each other (spec 015 T052). */

export type MapPoint = { id: string; lat: number; lng: number }

type Place = { x: number; y: number }

/**
 * Points closer on the screen than `gap` pixels share one marker. Each point
 * joins the first group whose first point is near, so the list order, which is
 * the numbering, decides and the same view always groups the same way.
 */
export function groupNear<P extends MapPoint>(
  points: ReadonlyArray<P>,
  place: (point: P) => Place,
  gap: number
): P[][] {
  const groups: Array<{ at: Place; members: P[] }> = []
  for (const point of points) {
    const at = place(point)
    const near = groups.find((g) => Math.hypot(g.at.x - at.x, g.at.y - at.y) < gap)
    if (near) near.members.push(point)
    else groups.push({ at, members: [point] })
  }
  return groups.map((g) => g.members)
}

/** `[[west, south], [east, north]]` around the points, or null for none. */
export function boundsOf(
  points: ReadonlyArray<MapPoint>
): [[number, number], [number, number]] | null {
  if (!points.length) return null
  const lngs = points.map((p) => p.lng)
  const lats = points.map((p) => p.lat)
  return [
    [Math.min(...lngs), Math.min(...lats)],
    [Math.max(...lngs), Math.max(...lats)]
  ]
}

/** Six decimals are about 10 cm, finer than anyone can click. */
export const roundPoint = ({ lat, lng }: { lat: number; lng: number }) => ({
  lat: Number(lat.toFixed(6)),
  // Panning past the date line counts on; a stored longitude does not.
  lng: Number((((((lng + 180) % 360) + 360) % 360) - 180).toFixed(6))
})

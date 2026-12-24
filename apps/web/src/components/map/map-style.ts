import type { ExpressionSpecification, StyleSpecification } from 'maplibre-gl'

/**
 * The street map drawn with our four colours (spec 015 T052, FR-074, FR-076).
 *
 * The data is one PMTiles file in the Protomaps layout, on our own address
 * (ADR 0016). No `glyphs` and no `sprite`: the library then draws letters in
 * the browser with the fonts the page already has, Arabic included, so the map
 * asks nobody for fonts or icons.
 */

export type MapLook = {
  land: string
  street: string
  label: string
  /** The page's font families, in order. */
  fonts: string[]
}

const GENERIC = /^(system-ui|sans-serif|serif|monospace|ui-.*|.*Fallback)$/i

/** The look of the page the map is on, read from its tokens. */
export function readLook(element: Element): MapLook {
  const style = getComputedStyle(element)
  const token = (name: string) => style.getPropertyValue(name).trim()
  return {
    land: token('--muted'),
    street: token('--background'),
    label: token('--foreground'),
    fonts: style.fontFamily
      .split(',')
      .map((f) => f.trim().replace(/^["']|["']$/g, ''))
      .filter((f) => f && !GENERIC.test(f))
  }
}

const byZoom = (...stops: number[]): ExpressionSpecification =>
  ['interpolate', ['exponential', 1.6], ['zoom'], ...stops] as ExpressionSpecification

export function mapStyle(look: MapLook, locale: string, tiles: string | null): StyleSpecification {
  const ground = {
    id: 'ground',
    type: 'background',
    paint: { 'background-color': look.land }
  } as const
  if (!tiles) return { version: 8, sources: {}, layers: [ground] }

  const name: ExpressionSpecification = ['coalesce', ['get', `name:${locale}`], ['get', 'name']]
  const streets = (
    id: string,
    kinds: string[],
    minzoom: number,
    width: ExpressionSpecification
  ) => ({
    id,
    type: 'line' as const,
    source: 'streets',
    'source-layer': 'roads',
    minzoom,
    filter: ['in', ['get', 'kind'], ['literal', kinds]] as ExpressionSpecification,
    layout: { 'line-cap': 'round' as const, 'line-join': 'round' as const },
    paint: { 'line-color': look.street, 'line-width': width }
  })
  const label = {
    'text-field': name,
    'text-font': look.fonts
  }
  const ink = {
    'text-color': look.label,
    'text-halo-color': look.land,
    'text-halo-width': 1.5
  }
  return {
    version: 8,
    sources: { streets: { type: 'vector', url: `pmtiles://${tiles}` } },
    layers: [
      ground,
      {
        id: 'water',
        type: 'fill',
        source: 'streets',
        'source-layer': 'water',
        filter: ['==', ['geometry-type'], 'Polygon'],
        paint: { 'fill-color': look.street }
      },
      {
        id: 'borders',
        type: 'line',
        source: 'streets',
        'source-layer': 'boundaries',
        paint: { 'line-color': look.label, 'line-width': 0.5, 'line-dasharray': [4, 3] }
      },
      streets('minor', ['minor_road'], 12, byZoom(12, 0.4, 15, 3, 18, 14)),
      streets('major', ['major_road'], 8, byZoom(8, 0.4, 12, 1.6, 15, 6, 18, 24)),
      streets('highway', ['highway'], 4, byZoom(4, 0.4, 10, 1.8, 15, 9, 18, 32)),
      {
        id: 'street-names',
        type: 'symbol',
        source: 'streets',
        'source-layer': 'roads',
        minzoom: 14,
        filter: ['in', ['get', 'kind'], ['literal', ['major_road', 'highway']]],
        layout: { ...label, 'symbol-placement': 'line', 'text-size': 12 },
        paint: ink
      },
      {
        id: 'places',
        type: 'symbol',
        source: 'streets',
        'source-layer': 'places',
        layout: {
          ...label,
          'text-size': ['match', ['get', 'kind'], ['country', 'region', 'locality'], 15, 12],
          'text-max-width': 8,
          'symbol-sort-key': ['coalesce', ['get', 'sort_key'], ['get', 'min_zoom'], 0]
        },
        paint: ink
      }
    ]
  }
}

'use client'

import 'maplibre-gl/dist/maplibre-gl.css'

import type { Map as StreetMap, Marker } from 'maplibre-gl'
import { useLocale, useTranslations } from 'next-intl'
import { useEffect, useEffectEvent, useRef, useState } from 'react'

import { Icon } from '@/components/ui/icon'
import { cn } from '@/lib/utils'

import { loadMapLibrary } from './library'
import { mapStyle, readLook } from './map-style'
import { boundsOf, groupNear, roundPoint, type MapPoint } from './points'

/** Markers closer than this, in screen pixels, share one. */
const GAP = 34

export type NumberedPoint = MapPoint & {
  /** The number it has in the list beside the map. */
  number: number
  name: string
  nearestId?: string | null
}

const CIRCLE =
  'flex size-8 cursor-pointer items-center justify-center rounded-full border-2 border-foreground text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-foreground'
const CHOSEN = 'ring-2 ring-foreground ring-offset-4 ring-offset-background'

/**
 * A company's branches among ours (FR-067). Competitors are outlined numbered
 * circles and we are solid diamonds, so shape and fill tell them apart without
 * colour. The page lists the same branches, so nothing is only on the map.
 *
 * With `onPlace` a click also chooses a position; the button does the same for
 * someone who does not use a mouse.
 */
export function BranchMap({
  branches,
  own,
  tiles,
  isOwn = false,
  chosenId = null,
  onChoose,
  placed = null,
  onPlace,
  className
}: {
  branches: ReadonlyArray<NumberedPoint>
  own: ReadonlyArray<MapPoint & { name: string }>
  /** The street map file (`mapTilesUrl`), or null for a map without streets. */
  tiles: string | null
  /** The branches are ours: numbered as well, but solid. */
  isOwn?: boolean
  chosenId?: string | null
  onChoose?: (id: string) => void
  placed?: { lat: number; lng: number } | null
  onPlace?: (point: { lat: number; lng: number }) => void
  className?: string
}) {
  const t = useTranslations('Records.map')
  const locale = useLocale()
  const box = useRef<HTMLDivElement>(null)
  const map = useRef<StreetMap | null>(null)
  const circles = useRef(new Map<string, HTMLElement>())
  const [ready, setReady] = useState(false)
  const [drawn, setDrawn] = useState(false)
  const [problem, setProblem] = useState<'map' | 'streets' | null>(tiles ? null : 'streets')
  // A page that is loaded again brings equal lists in new arrays.
  const shown = JSON.stringify([branches, own, isOwn])

  const choose = useEffectEvent((id: string) => onChoose?.(id))
  const place = useEffectEvent((point: { lat: number; lng: number }) =>
    onPlace?.(roundPoint(point))
  )
  const words = useEffectEvent(() => ({
    'Map.Title': t('label'),
    'Marker.Title': t('label'),
    'CooperativeGesturesHandler.WindowsHelpText': t('zoomHelp'),
    'CooperativeGesturesHandler.MacHelpText': t('zoomHelpMac'),
    'CooperativeGesturesHandler.MobileHelpText': t('moveHelp')
  }))
  const firstView = useEffectEvent(() => {
    const near = new Set(branches.map((b) => b.nearestId))
    const wanted = placed
      ? [{ id: '', ...placed }]
      : branches.length
        ? [...branches, ...own.filter((o) => near.has(o.id))]
        : own
    const bounds = boundsOf(wanted)
    return bounds
      ? { bounds, fitBoundsOptions: { padding: 48, maxZoom: 14 } }
      : // Nothing to show yet: the Gulf.
        { center: [47, 24.5] as [number, number], zoom: 4 }
  })

  useEffect(() => {
    const container = box.current
    if (!container) return
    let live = true
    let theme: MutationObserver | undefined
    void (async () => {
      try {
        const { Map: Library } = await loadMapLibrary()
        const look = readLook(container)
        // Letters are drawn with these, so they have to be here first.
        await Promise.all(
          look.fonts.map((f) => document.fonts?.load(`medium "${f}"`, 'Aب').catch(() => []))
        )
        if (!live) return
        const created = new Library({
          container,
          style: mapStyle(look, locale, tiles),
          ...firstView(),
          maxZoom: 18,
          attributionControl: false,
          cooperativeGestures: true,
          dragRotate: false,
          pitchWithRotate: false,
          touchPitch: false,
          locale: words()
        })
        created.touchZoomRotate.disableRotation()
        created.keyboard.disableRotation()
        created.on('click', (event) => place(event.lngLat))
        created.on('error', () => setProblem('streets'))
        created.once('idle', () => setDrawn(true))
        map.current = created
        theme = new MutationObserver(() =>
          created.setStyle(mapStyle(readLook(container), locale, tiles))
        )
        theme.observe(document.documentElement, { attributeFilter: ['data-theme'] })
        setReady(true)
      } catch {
        // No WebGL, or the library did not arrive. The list has everything.
        if (live) setProblem('map')
      }
    })()
    return () => {
      live = false
      theme?.disconnect()
      map.current?.remove()
      map.current = null
      setReady(false)
      setDrawn(false)
    }
  }, [locale, tiles])

  useEffect(() => {
    const here = map.current
    if (!ready || !here) return
    const [points, ours, solid] = JSON.parse(shown) as [
      NumberedPoint[],
      Array<MapPoint & { name: string }>,
      boolean
    ]
    let live = true
    let markers: Marker[] = []
    let stop = () => {}
    void loadMapLibrary().then(({ Marker: Pin }) => {
      if (!live) return
      const add = (element: HTMLElement, at: MapPoint) =>
        new Pin({ element }).setLngLat([at.lng, at.lat]).addTo(here)
      const fixed = solid
        ? []
        : ours.map((o) => {
            const diamond = document.createElement('div')
            diamond.setAttribute('role', 'img')
            diamond.setAttribute('aria-label', t('ours', { name: o.name }))
            diamond.title = o.name
            const shape = document.createElement('span')
            shape.className = 'block size-4 rotate-45 border-2 border-background bg-foreground'
            diamond.append(shape)
            return add(diamond, o)
          })
      const draw = () => {
        const focused = markers.some((m) => m.getElement().contains(document.activeElement))
        markers.forEach((m) => m.remove())
        circles.current = new Map()
        const groups = groupNear(points, (p) => here.project([p.lng, p.lat]), GAP)
        markers = groups.map((group) => {
          const first = group[0]!
          const button = document.createElement('button')
          button.type = 'button'
          if (group.length === 1) {
            button.className = cn(CIRCLE, solid ? 'bg-foreground text-background' : 'bg-background')
            button.textContent = String(first.number)
            button.setAttribute('aria-label', `${first.number}. ${first.name}`)
            button.title = first.name
            circles.current.set(first.id, button)
          } else {
            const numbers = group.map((p) => p.number).join(', ')
            button.className = cn(
              CIRCLE,
              'w-auto min-w-11 border-4 border-double px-2',
              solid ? 'bg-foreground text-background' : 'bg-background'
            )
            button.textContent = group.length > 3 ? `${first.number}…` : numbers
            button.setAttribute('aria-label', t('groupLabel', { count: group.length, numbers }))
          }
          button.addEventListener('click', (event) => {
            // The map below must not take this for a position.
            event.stopPropagation()
            if (group.length === 1) return choose(first.id)
            here.fitBounds(boundsOf(group)!, {
              padding: 80,
              maxZoom: Math.min(here.getZoom() + 3, 18)
            })
          })
          return add(button, first)
        })
        // Zooming replaced the marker that had the focus.
        if (focused) here.getCanvas().focus({ preventScroll: true })
        here.getContainer().dispatchEvent(new Event('markers'))
      }
      draw()
      here.on('zoomend', draw)
      stop = () => {
        here.off('zoomend', draw)
        fixed.forEach((m) => m.remove())
        markers.forEach((m) => m.remove())
        circles.current = new Map()
      }
    })
    return () => {
      live = false
      stop()
    }
  }, [ready, shown, t])

  // The choice changes a marker in place, so the one just pressed keeps focus.
  useEffect(() => {
    const container = box.current
    const mark = () => {
      for (const [id, element] of circles.current) {
        const is = id === chosenId
        CHOSEN.split(' ').forEach((c) => element.classList.toggle(c, is))
        if (is) element.setAttribute('aria-current', 'true')
        else element.removeAttribute('aria-current')
      }
    }
    mark()
    container?.addEventListener('markers', mark)
    return () => container?.removeEventListener('markers', mark)
  }, [chosenId])

  const at = placed ? `${placed.lat},${placed.lng}` : null
  useEffect(() => {
    const here = map.current
    if (!ready || !here || !at) return
    const [lat, lng] = at.split(',').map(Number) as [number, number]
    let pin: Marker | undefined
    let live = true
    void loadMapLibrary().then(({ Marker: Pin }) => {
      if (!live) return
      const ring = document.createElement('div')
      ring.setAttribute('role', 'img')
      ring.setAttribute('aria-label', t('placed'))
      ring.className = cn(
        'size-6 rounded-full border-2 border-foreground',
        isOwn ? 'bg-foreground' : 'bg-background',
        CHOSEN
      )
      pin = new Pin({ element: ring }).setLngLat([lng, lat]).addTo(here)
    })
    return () => {
      live = false
      pin?.remove()
    }
  }, [ready, at, isOwn, t])

  const zoom = (by: 1 | -1) => map.current?.easeTo({ zoom: map.current.getZoom() + by })
  const control =
    'flex size-11 cursor-pointer items-center justify-center rounded-md border border-input bg-background text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foreground'

  return (
    <div className="flex flex-col gap-2">
      <div className={cn('relative isolate overflow-hidden rounded-sm bg-muted', className)}>
        <div
          ref={box}
          className={cn('absolute! inset-0', onPlace && '[&_canvas]:cursor-crosshair')}
          data-map={problem === 'map' ? 'failed' : drawn ? 'drawn' : 'loading'}
        />
        {ready ? (
          <div className="absolute end-2 top-2 z-10 flex flex-col gap-1">
            <button type="button" className={control} onClick={() => zoom(1)}>
              <Icon name="plus" />
              <span className="sr-only">{t('zoomIn')}</span>
            </button>
            <button type="button" className={control} onClick={() => zoom(-1)}>
              <Icon name="minus" />
              <span className="sr-only">{t('zoomOut')}</span>
            </button>
          </div>
        ) : null}
        {tiles ? (
          // The licence of the map data asks for this, on the map.
          <a
            href="https://www.openstreetmap.org/copyright"
            target="_blank"
            rel="noreferrer"
            dir="ltr"
            className="absolute end-0 bottom-0 z-10 bg-background px-2 py-1 text-xs text-foreground underline underline-offset-2"
          >
            © OpenStreetMap
          </a>
        ) : null}
      </div>
      {onPlace && ready ? (
        <button
          type="button"
          className="min-h-8 cursor-pointer self-start text-sm underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foreground"
          onClick={() => map.current && onPlace(roundPoint(map.current.getCenter()))}
        >
          {t('placeCentre')}
        </button>
      ) : null}
      {problem ? (
        <p role="status" className="text-xs text-muted-foreground">
          {t(problem === 'map' ? 'noMap' : 'noStreets')}
        </p>
      ) : null}
    </div>
  )
}

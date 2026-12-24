import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { NextIntlClientProvider } from 'next-intl'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import en from '../../../../messages/en.json'
import { BranchMap } from '../branch-map'
import { mapStyle } from '../map-style'
import { boundsOf, groupNear, roundPoint } from '../points'

type Handler = (event?: unknown) => void

/** Stands in for the library: jsdom has no WebGL. One degree is `scale` pixels. */
const fake = vi.hoisted(() => {
  const state = { scale: 10_000, fail: false, maps: [] as unknown[] }
  class Map {
    handlers: Record<string, Handler[]> = {}
    options: Record<string, unknown>
    container: HTMLElement
    touchZoomRotate = { disableRotation: () => {} }
    keyboard = { disableRotation: () => {} }
    setStyle = vi.fn()
    fitBounds = vi.fn()
    easeTo = vi.fn()
    remove = vi.fn()
    constructor(options: Record<string, unknown>) {
      if (state.fail) throw new Error('no WebGL')
      this.options = options
      this.container = options.container as HTMLElement
      state.maps.push(this)
    }
    on(name: string, handler: Handler) {
      ;(this.handlers[name] ??= []).push(handler)
    }
    once = this.on
    off(name: string, handler: Handler) {
      this.handlers[name] = (this.handlers[name] ?? []).filter((h) => h !== handler)
    }
    fire(name: string, event?: unknown) {
      this.handlers[name]?.forEach((h) => h(event))
    }
    project([lng, lat]: [number, number]) {
      return { x: lng * state.scale, y: -lat * state.scale }
    }
    getZoom = () => 12
    getCenter = () => ({ lat: 24.71234567, lng: 46.67654321 })
    getCanvas = () => this.container
    getContainer = () => this.container
  }
  class Marker {
    element: HTMLElement
    constructor({ element }: { element: HTMLElement }) {
      this.element = element
    }
    setLngLat() {
      return this
    }
    addTo(map: Map) {
      map.container.append(this.element)
      return this
    }
    getElement = () => this.element
    remove() {
      this.element.remove()
    }
  }
  return { state, library: { Map, Marker } }
})
vi.mock('../library', () => ({ loadMapLibrary: async () => fake.library }))

type FakeMap = InstanceType<typeof fake.library.Map>
const map = () => fake.state.maps.at(-1) as FakeMap

beforeEach(() => {
  Object.assign(fake.state, { scale: 10_000, fail: false, maps: [] })
})
afterEach(cleanup)

const show = (ui: ReactNode) =>
  render(
    <NextIntlClientProvider locale="en" messages={en}>
      {ui}
    </NextIntlClientProvider>
  )

const branches = [
  { id: 'a', number: 1, name: 'Olaya', lat: 24.69, lng: 46.68, nearestId: 'o1' },
  { id: 'b', number: 2, name: 'Tahlia', lat: 24.7, lng: 46.69, nearestId: 'o1' },
  { id: 'c', number: 3, name: 'Malqa', lat: 24.7005, lng: 46.6905, nearestId: 'o1' }
]
const own = [
  { id: 'o1', name: 'Ours near', lat: 24.695, lng: 46.685 },
  { id: 'o2', name: 'Ours far', lat: 21.5, lng: 39.2 }
]

describe('points', () => {
  it('groups points that would cover each other, in list order', () => {
    const at = (p: { lat: number; lng: number }) => ({ x: p.lng, y: p.lat })
    const p = (id: string, lng: number) => ({ id, lat: 0, lng })
    const ids = groupNear([p('a', 0), p('b', 100), p('c', 5), p('d', 104)], at, 10).map((g) =>
      g.map((m) => m.id)
    )
    expect(ids).toEqual([
      ['a', 'c'],
      ['b', 'd']
    ])
    expect(groupNear([], at, 10)).toEqual([])
  })
  it('finds the bounds, and none for no points', () => {
    expect(boundsOf(branches)).toEqual([
      [46.68, 24.69],
      [46.6905, 24.7005]
    ])
    expect(boundsOf([])).toBeNull()
  })
  it('keeps six decimals and brings a longitude back into range', () => {
    expect(roundPoint({ lat: 24.123456789, lng: 406.68 })).toEqual({ lat: 24.123457, lng: 46.68 })
    expect(roundPoint({ lat: 0, lng: -190 }).lng).toBe(170)
  })
})

describe('mapStyle', () => {
  const look = { land: 'a', street: 'b', label: 'c', fonts: ['Open Sans', 'Noto Sans Arabic'] }
  it('asks nobody for fonts or icons, and only our file for streets (V26)', () => {
    const style = mapStyle(look, 'ar', 'https://tiles.example/x.pmtiles')
    expect(style.glyphs).toBeUndefined()
    expect(style.sprite).toBeUndefined()
    expect(style.sources).toEqual({
      streets: { type: 'vector', url: 'pmtiles://https://tiles.example/x.pmtiles' }
    })
  })
  it('names places in the language of the page, then in their own', () => {
    const places = mapStyle(look, 'ar', 'x').layers.find((l) => l.id === 'places')
    expect(places).toHaveProperty('layout.text-field', [
      'coalesce',
      ['get', 'name:ar'],
      ['get', 'name']
    ])
    expect(places).toHaveProperty('layout.text-font', look.fonts)
  })
  it('is a plain ground without a file', () => {
    expect(mapStyle(look, 'en', null).layers).toHaveLength(1)
  })
})

describe('BranchMap', () => {
  it('numbers the branches like the list and marks ours by another shape', async () => {
    show(<BranchMap branches={branches.slice(0, 2)} own={own} tiles={null} chosenId="b" />)
    const olaya = await screen.findByRole('button', { name: '1. Olaya' })
    expect(olaya).toHaveTextContent('1')
    expect(olaya).not.toHaveAttribute('aria-current')
    await waitFor(() =>
      expect(screen.getByRole('button', { name: '2. Tahlia' })).toHaveAttribute(
        'aria-current',
        'true'
      )
    )
    expect(screen.getByRole('img', { name: 'Our branch: Ours near' })).toBeInTheDocument()
  })

  it('opens on the branches and our nearest ones, not on our whole country', async () => {
    show(<BranchMap branches={branches} own={own} tiles={null} />)
    await screen.findByRole('button', { name: '1. Olaya' })
    expect(map().options.bounds).toEqual([
      [46.68, 24.69],
      [46.6905, 24.7005]
    ])
  })

  it('puts close branches in one marker that zooms in, and splits it after', async () => {
    const onChoose = vi.fn()
    fake.state.scale = 1000
    show(<BranchMap branches={branches} own={[]} tiles={null} onChoose={onChoose} />)
    const group = await screen.findByRole('button', { name: /^3 branches close together: 1, 2, 3/ })
    fireEvent.click(group)
    expect(map().fitBounds).toHaveBeenCalledOnce()
    expect(onChoose).not.toHaveBeenCalled()
    fake.state.scale = 1_000_000
    act(() => map().fire('zoomend'))
    fireEvent.click(screen.getByRole('button', { name: '3. Malqa' }))
    expect(onChoose).toHaveBeenCalledExactlyOnceWith('c')
  })

  it('moves the choice without replacing the marker that was pressed', async () => {
    const at = (chosenId: string) => (
      <NextIntlClientProvider locale="en" messages={en}>
        <BranchMap
          branches={[...branches].slice(0, 2)}
          own={own}
          tiles={null}
          chosenId={chosenId}
        />
      </NextIntlClientProvider>
    )
    const { rerender } = render(at('a'))
    const tahlia = await screen.findByRole('button', { name: '2. Tahlia' })
    rerender(at('b'))
    expect(screen.getByRole('button', { name: '2. Tahlia' })).toBe(tahlia)
    expect(tahlia).toHaveAttribute('aria-current', 'true')
  })

  it('places a branch by a click, and without a mouse from the middle', async () => {
    const onPlace = vi.fn()
    show(<BranchMap branches={[]} own={[]} tiles={null} onPlace={onPlace} />)
    const middle = await screen.findByRole('button', { name: 'Use the middle of the map' })
    act(() => map().fire('click', { lngLat: { lat: 24.7, lng: 46.7 } }))
    expect(onPlace).toHaveBeenLastCalledWith({ lat: 24.7, lng: 46.7 })
    fireEvent.click(middle)
    expect(onPlace).toHaveBeenLastCalledWith({ lat: 24.712346, lng: 46.676543 })
  })

  it('draws the streets again when the theme changes, and cleans up', async () => {
    const { unmount } = show(<BranchMap branches={branches} own={own} tiles={null} />)
    await screen.findByRole('button', { name: '1. Olaya' })
    act(() => document.documentElement.setAttribute('data-theme', 'light'))
    await waitFor(() => expect(map().setStyle).toHaveBeenCalledOnce())
    unmount()
    expect(map().remove).toHaveBeenCalledOnce()
    document.documentElement.removeAttribute('data-theme')
  })

  it('says so when the map cannot be drawn', async () => {
    fake.state.fail = true
    show(<BranchMap branches={branches} own={own} tiles={null} />)
    expect(await screen.findByText(en.Records.map.noMap)).toBeVisible()
  })

  it('says so when there are no streets, and still shows the branches', async () => {
    show(<BranchMap branches={branches} own={own} tiles={null} />)
    expect(await screen.findByText(en.Records.map.noStreets)).toBeVisible()
    expect(await screen.findByRole('button', { name: '1. Olaya' })).toBeInTheDocument()
  })
})

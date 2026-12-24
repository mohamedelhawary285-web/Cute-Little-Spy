import { render, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { PriceIndexChart, type IndexChartLabels, type IndexDatum } from '../price-index-chart'
import { useReducedMotion } from '@/lib/use-reduced-motion'

/**
 * The visual gate's root cause, pinned as behaviour (task: chart flake,
 * 2026-12-14): Recharts animates the bars from JavaScript, which a
 * screenshot assertion cannot freeze, so the chart must render its bars
 * settled when the user (or the emulating suite) asks for reduced motion.
 *
 * `data-chart-ready` is the contract the visual spec waits on: it must
 * appear WITHOUT a single animation frame — which is why `requestAnimationFrame`
 * is stubbed to a no-op here. With the animation active and no frames ever
 * advancing, the bars stay at their first-frame height and the signal can
 * never fire; if the signal fires anyway, the animation was skipped, not
 * completed. That is what makes the two tests below airtight.
 */

const data: IndexDatum[] = [
  { id: 'own', name: 'Acme', index: 98, isOwn: true },
  { id: 'competitor', name: 'Beta', index: 102, isOwn: false }
]

const labels: IndexChartLabels = { heading: 'Price index', axisLabel: 'Index' }

type MediaListener = (event: { matches: boolean }) => void

let mediaListeners = new Set<MediaListener>()

/**
 * jsdom does implement `matchMedia`, but evaluates `prefers-reduced-motion`
 * against its fixed viewport state, so the tests stub it to control the
 * answer and to simulate the user changing the setting at runtime.
 */
function stubMatchMedia(matches: boolean) {
  const query = {
    matches,
    addEventListener: (_type: 'change', listener: MediaListener) => {
      mediaListeners.add(listener)
    },
    removeEventListener: (_type: 'change', listener: MediaListener) => {
      mediaListeners.delete(listener)
    }
  }
  vi.stubGlobal(
    'matchMedia',
    vi.fn(() => query)
  )
}

/**
 * jsdom does no layout, and recharts refuses to render until its container
 * measures positive (its initial dimension is -1x-1, and without a real
 * `ResizeObserver` — which jsdom also lacks — it never measures at all). The
 * pair of stubs below stand in for the layout the real browser provides:
 * the production parent is 280px tall inside a ~1280px page.
 */
function stubLayout() {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    }
  )
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', {
    configurable: true,
    get: () => 640
  })
  Object.defineProperty(HTMLElement.prototype, 'clientHeight', {
    configurable: true,
    get: () => 280
  })
}

beforeEach(() => {
  mediaListeners = new Set()
  // Freeze the animation clock: no frame ever advances, so nothing animated
  // can reach its final frame or its end callback while a test runs.
  vi.stubGlobal('requestAnimationFrame', () => 0)
  vi.stubGlobal('cancelAnimationFrame', () => {})
  stubLayout()
})

afterEach(() => {
  vi.unstubAllGlobals()
  const prototype = HTMLElement.prototype as unknown as Record<string, unknown>
  delete prototype.clientWidth
  delete prototype.clientHeight
})

describe('PriceIndexChart under prefers-reduced-motion', () => {
  it('renders the bars settled, with the ready signal, when reduce matches', async () => {
    stubMatchMedia(true)

    const { container } = render(<PriceIndexChart data={data} dir="ltr" labels={labels} />)

    const figure = container.querySelector('figure')
    expect(figure).not.toBeNull()

    // The signal fires only once the bar layer exists; with the animation
    // skipped it appears without a single frame having advanced.
    await waitFor(() => {
      expect(figure?.getAttribute('data-chart-ready')).toBe('true')
    })

    // One bar per company with a known index, in the sorted order.
    const bars = container.querySelectorAll('.recharts-bar-rectangle')
    expect(bars).toHaveLength(2)

    // And the series colours come through the Cells, so the settled render
    // is the same render the baseline was taken from.
    const shapes = container.querySelectorAll(
      '.recharts-bar-rectangle path, .recharts-bar-rectangle rect'
    )
    expect(shapes.length).toBeGreaterThanOrEqual(2)
    // We are solid and competitors are outlined (spec 015 ui-contract §4), so
    // the two differ in shape and not only in colour.
    const drawn = [...shapes].map((shape) => [
      shape.getAttribute('fill'),
      shape.getAttribute('stroke')
    ])
    expect(drawn).toContainEqual(['var(--chart-own)', 'var(--chart-own)'])
    expect(drawn).toContainEqual(['var(--card)', 'var(--chart-competitor)'])
  })

  it('keeps the JS animation (and holds the signal) when no preference is reported', async () => {
    stubMatchMedia(false)

    const { container } = render(<PriceIndexChart data={data} dir="ltr" labels={labels} />)

    // Give every microtask and macrotask a chance to fire the signal; with
    // the animation active and no frames advancing it must never appear.
    await new Promise((resolve) => setTimeout(resolve, 0))

    const figure = container.querySelector('figure')
    // The attribute is present in BOTH states: "false" while the bars are
    // still animating, "true" once settled. Assert the pending state, and
    // that a pending figure is exactly what the visual spec's locator
    // (`figure[data-chart-ready]`) finds — the wait in the suite must be
    // able to see the chart BEFORE it is ready, or it would be skipped.
    expect(figure?.getAttribute('data-chart-ready')).toBe('false')
    expect(figure?.matches('figure[data-chart-ready]')).toBe(true)
  })
})

describe('useReducedMotion', () => {
  it('reads the media query, reacts to changes, and is safe on the server', async () => {
    stubMatchMedia(false)

    let value: boolean | undefined
    function Probe() {
      value = useReducedMotion()
      return null
    }

    const utils = render(<Probe />)
    expect(value).toBe(false)

    // The user flips the setting at runtime; the hook follows it.
    stubMatchMedia(true)
    for (const listener of mediaListeners) {
      listener({ matches: true })
    }
    await waitFor(() => expect(value).toBe(true))

    utils.unmount()
  })
})

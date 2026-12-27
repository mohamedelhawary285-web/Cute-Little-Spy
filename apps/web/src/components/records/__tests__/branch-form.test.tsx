import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import en from '../../../../messages/en.json'
import { formatDistance, spread } from '@/lib/records/format'

import { BranchForm } from '../branch-form'
import { pictureFile, show, standIns } from './helpers'

const router = vi.hoisted(() => ({ refresh: vi.fn() }))
const actions = vi.hoisted(() => ({ saveBranch: vi.fn() }))
vi.mock('@/i18n/navigation', () => ({ useRouter: () => router }))
vi.mock('@/lib/records/actions', () => actions)
// The map has its own tests; here it is a button that places the branch.
vi.mock('@/components/map/branch-map', () => ({
  BranchMap: ({ onPlace }: { onPlace: (p: { lat: number; lng: number }) => void }) => (
    <button type="button" onClick={() => onPlace({ lat: 24.7, lng: 46.68 })}>
      map
    </button>
  )
}))

const t = en.Records
const company = { id: 'c1', name: 'Beta', isOwn: false }
const riyadh = { id: 'r1', name: 'Riyadh', country: 'SA' }
const jeddah = { id: 'r2', name: 'Jeddah', country: 'SA' }
const base = {
  company,
  regions: [riyadh, jeddah],
  canAddRegion: false,
  around: { branches: [], own: [], tiles: null },
  today: '2026-12-24'
}
const sent = () => Object.fromEntries(actions.saveBranch.mock.calls[0]![0] as FormData)
const type = (label: RegExp | string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
const save = () => fireEvent.click(screen.getByRole('button', { name: t.branch.save }))

beforeAll(standIns)
beforeEach(() => {
  actions.saveBranch.mockReset().mockResolvedValue({ status: 'saved', sent: true, id: 'b9' })
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('BranchForm', () => {
  it('saves a branch with the place chosen on the map', async () => {
    show(<BranchForm {...base} />)
    fireEvent.click(screen.getByRole('button', { name: t.branch.add }))
    type(t.branch.name, 'Olaya')
    type(t.branch.region, 'r2')
    expect(screen.getByText(t.branch.clickMap)).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'map' }))
    expect(screen.getByText('24.70000, 46.68000')).toBeVisible()
    save()
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(t.branch.saved))
    expect(sent()).toEqual({
      tenant: 'team-1',
      company_id: 'c1',
      name: 'Olaya',
      address: '',
      region_id: 'r2',
      lat: '24.7',
      lng: '46.68'
    })
  })

  it('sets the location of a branch that has none, and can remove it again', async () => {
    const branch = {
      id: 'b1',
      name: 'Al Rawdah',
      address: null,
      regionId: 'r1',
      lat: null,
      lng: null,
      approved: true
    }
    show(<BranchForm {...base} branch={branch} />)
    fireEvent.click(screen.getByRole('button', { name: 'Set location Al Rawdah' }))
    // It was approved, so the form asks why and says what follows.
    expect(screen.getByText(t.approvedEdit)).toBeVisible()
    expect(screen.getByLabelText(t.branch.region)).toHaveValue('r1')
    fireEvent.click(screen.getByRole('button', { name: 'map' }))
    fireEvent.click(screen.getByRole('button', { name: t.branch.clearLocation }))
    save()
    await waitFor(() => expect(actions.saveBranch).toHaveBeenCalled())
    expect(sent()).toMatchObject({ id: 'b1', lat: '', lng: '' })
  })

  it('chooses the only region, and lets an Admin name the first one', () => {
    show(<BranchForm {...base} regions={[riyadh]} />)
    fireEvent.click(screen.getByRole('button', { name: t.branch.add }))
    expect(screen.getByLabelText(t.branch.region)).toHaveValue('r1')
    cleanup()
    show(<BranchForm {...base} regions={[]} canAddRegion />)
    fireEvent.click(screen.getByRole('button', { name: t.branch.add }))
    expect(screen.getByLabelText(t.branch.region)).toHaveAttribute('name', 'region_name')
    cleanup()
    show(<BranchForm {...base} regions={[]} />)
    fireEvent.click(screen.getByRole('button', { name: t.branch.add }))
    expect(screen.getByRole('alert')).toHaveTextContent(t.branch.noRegion)
  })

  it('keeps a refused picture without saving the branch a second time', async () => {
    const answers = [{ code: 'type' }, { id: 'p1', sent: true }]
    vi.stubGlobal('fetch', async (_url: string, init: RequestInit) =>
      init.method === 'HEAD' ? new Response() : Response.json(answers.shift())
    )
    const { container } = show(<BranchForm {...base} regions={[riyadh]} />)
    fireEvent.click(screen.getByRole('button', { name: t.branch.add }))
    type(t.branch.name, 'Olaya')
    fireEvent.change(container.querySelector('input[type=file]')!, {
      target: { files: [pictureFile('a.png')] }
    })
    type(t.pictures.text, 'Storefront')
    save()
    expect(await screen.findByText(t.errors.branchPicturesLeft)).toBeVisible()
    expect(screen.queryByLabelText(t.branch.name)).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: t.pictures.save }))
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(t.branch.saved))
    expect(actions.saveBranch).toHaveBeenCalledOnce()
  })
})

describe('distances', () => {
  it('are metres when close, then kilometres, in Latin digits', () => {
    expect(formatDistance('en', 40)).toBe('40 m')
    expect(formatDistance('en', 412)).toBe('0.4 km')
    expect(formatDistance('en', 9_460)).toBe('9.5 km')
    expect(formatDistance('en', 845_200)).toBe('845 km')
    expect(formatDistance('ar', 1_200)).toMatch(/^1\.2 /)
  })
  it('keep their order on the line and never cover each other', () => {
    expect(spread([400, 1200, 3800, 9500])).toEqual([14.5, 22.5, 44.6, 95])
    const crowded = spread([1, 2, 3, 9000, 9001, 9002, 9003, 9004])
    crowded.slice(1).forEach((p, i) => expect(p - crowded[i]!).toBeGreaterThanOrEqual(7.9))
    expect(Math.min(...crowded)).toBeGreaterThanOrEqual(11)
    expect(Math.max(...crowded)).toBeLessThanOrEqual(95)
    expect(spread([0])).toEqual([11])
  })
})

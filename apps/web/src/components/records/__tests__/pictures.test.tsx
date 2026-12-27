import type { StoreImage } from '@cute-little-spy/api-client'
import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import en from '../../../../messages/en.json'
import { PictureGallery } from '../picture-gallery'
import { PictureUpload } from '../picture-upload'
import { pictureFile, show, standIns, TEAM } from './helpers'

const router = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }))
vi.mock('@/i18n/navigation', () => ({ useRouter: () => router }))
vi.mock('@/lib/records/actions', () => ({ savePicture: vi.fn(), removeRecord: vi.fn() }))

const t = en.Records.pictures
const post = vi.fn()
beforeAll(standIns)
beforeEach(() => {
  router.refresh.mockReset()
  post.mockReset()
  vi.stubGlobal('fetch', async (url: string, init: RequestInit) => {
    if (init.method === 'HEAD') return new Response()
    return Response.json(await post(url, Object.fromEntries(init.body as FormData)))
  })
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const open = () => {
  const { container } = show(
    <PictureUpload subject={{ location_id: 'b1' }} name="Olaya" today="2026-12-24" />
  )
  fireEvent.click(screen.getByRole('button', { name: t.add }))
  return container.querySelector<HTMLInputElement>('input[type=file]')!
}
const save = () => fireEvent.click(screen.getByRole('button', { name: t.save }))
const describeAs = (n: number, text: string) =>
  fireEvent.change(screen.getAllByLabelText(t.text)[n]!, { target: { value: text } })

describe('PictureUpload', () => {
  it('sends each picture on its own with what was written about it', async () => {
    post.mockResolvedValue({ id: 'p', sent: true })
    const input = open()
    fireEvent.change(input, { target: { files: [pictureFile('a.png'), pictureFile('b.png')] } })
    describeAs(0, ' Storefront ')
    describeAs(1, 'Shelf')
    fireEvent.change(screen.getAllByLabelText(/^Taken on/)[0]!, { target: { value: '2026-11-22' } })
    save()
    await waitFor(() => expect(screen.getByText(t.saved)).toBeVisible())
    expect(post).toHaveBeenCalledTimes(2)
    expect(post.mock.calls[0]).toEqual([
      `/api/pictures?tenant=${TEAM}`,
      expect.objectContaining({
        alt_text: 'Storefront',
        taken_on: '2026-11-22',
        location_id: 'b1'
      })
    ])
    expect(router.refresh).toHaveBeenCalled()
  })

  it('keeps a refused picture with its reason while the others go through (sc. 4)', async () => {
    post.mockImplementation(async (_url, form) =>
      form.alt_text === 'Not a picture' ? { code: 'type' } : { id: 'p', sent: true }
    )
    const input = open()
    fireEvent.change(input, {
      target: {
        files: [pictureFile('fake.png'), pictureFile('huge.png', 11e6), pictureFile('good.png')]
      }
    })
    describeAs(0, 'Not a picture')
    describeAs(1, 'Too large')
    describeAs(2, 'Good')
    save()
    await screen.findByText(en.Records.errors.picturesLeft)
    // The large one is refused here, before 11 MB are sent for nothing.
    expect(post).toHaveBeenCalledTimes(2)
    const rows = screen.getAllByRole('listitem')
    expect(rows).toHaveLength(2)
    expect(within(rows[0]!).getByText(t.refused.type)).toBeVisible()
    expect(within(rows[0]!).getByLabelText(t.text)).toHaveValue('Not a picture')
    expect(within(rows[1]!).getByText(t.refused.tooLarge)).toBeVisible()
  })

  it('asks for a description before anything is sent', () => {
    const input = open()
    fireEvent.change(input, { target: { files: [pictureFile('a.png')] } })
    save()
    return waitFor(() => {
      expect(screen.getByLabelText(t.text)).toHaveFocus()
      expect(screen.getByText(t.refused.text)).toBeVisible()
      expect(post).not.toHaveBeenCalled()
    })
  })

  it('never says "try again" when no answer came back', async () => {
    post.mockRejectedValue(new Error('offline'))
    const input = open()
    fireEvent.change(input, { target: { files: [pictureFile('a.png')] } })
    describeAs(0, 'Storefront')
    save()
    expect(await screen.findByText(t.refused.unknown)).toBeVisible()
  })

  it('leaves a chosen picture out again', () => {
    const input = open()
    fireEvent.change(input, { target: { files: [pictureFile('a.png')] } })
    fireEvent.click(screen.getByRole('button', { name: 'Leave out a.png' }))
    expect(screen.queryByLabelText(t.text)).toBeNull()
  })
})

const image = (over: Partial<StoreImage>): StoreImage => ({
  id: 'p1',
  alt_text: 'Storefront',
  taken_on: '2026-11-22',
  src: 'http://storage.test/1',
  url: null,
  review_state: 'approved',
  created_at: '2026-12-01T00:00:00Z',
  updated_at: '2026-12-01T00:00:00Z',
  confidence: null,
  location_id: 'b1',
  product_id: null,
  method: 'manual',
  source_locator: null,
  source_upload_id: null,
  ...over
})
const gallery = (picture: StoreImage, canEdit = false, canRemoveApproved = false) =>
  show(
    <PictureGallery
      pictures={[picture]}
      access={{ canEdit, canRemoveApproved }}
      today="2026-12-24"
    />
  )

describe('PictureGallery', () => {
  it('shows a picture with its description and day', () => {
    gallery(image({}))
    expect(screen.getAllByAltText('Storefront')[0]).toHaveAttribute('src', 'http://storage.test/1')
    expect(screen.getByRole('figure')).toHaveTextContent('Storefront, 22 Nov 2026')
    expect(screen.queryByRole('button', { name: /^Edit/ })).toBeNull()
  })

  it('links to a picture on another site and never loads it (V26)', () => {
    gallery(image({ src: null, url: 'https://elsewhere.test/a.jpg' }))
    expect(screen.queryByRole('img')).toBeNull()
    expect(screen.getByRole('link', { name: t.elsewhere })).toHaveAttribute(
      'href',
      'https://elsewhere.test/a.jpg'
    )
  })

  it('offers only what the role and the state allow', () => {
    gallery(image({}), true)
    expect(screen.getByRole('button', { name: 'Edit Storefront' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Remove Storefront' })).toBeNull()
    cleanup()
    gallery(image({}), true, true)
    expect(screen.getByRole('button', { name: 'Remove Storefront' })).toBeVisible()
    cleanup()
    gallery(image({ review_state: 'submitted' }), true, true)
    expect(screen.getByText(en.Records.state.awaiting)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Edit Storefront' })).toBeNull()
  })
})

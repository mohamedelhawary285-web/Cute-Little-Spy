import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { NextIntlClientProvider } from 'next-intl'
import type { ReactNode } from 'react'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import en from '../../../../messages/en.json'
import { FormTeamProvider } from '../form-team'
import { PriceForm } from '../price-form'
import { ProductForm } from '../product-form'
import { RemoveForm } from '../remove-form'

const actions = vi.hoisted(() => ({
  savePrice: vi.fn(),
  saveProduct: vi.fn(),
  removeRecord: vi.fn()
}))
vi.mock('@/lib/records/actions', () => actions)

// jsdom has no modal dialogs; these two lines stand in for the browser's.
beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true
  }
  HTMLDialogElement.prototype.close = function () {
    this.open = false
    this.dispatchEvent(new Event('close'))
  }
})
beforeEach(() => {
  for (const action of Object.values(actions)) action.mockReset()
})
afterEach(cleanup)

const show = (ui: ReactNode) =>
  render(
    <NextIntlClientProvider locale="en" messages={en}>
      <FormTeamProvider id="team-1">{ui}</FormTeamProvider>
    </NextIntlClientProvider>
  )
const type = (label: RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
const sent = (action: { mock: { calls: unknown[][] } }) =>
  Object.fromEntries(action.mock.calls[0]![0] as FormData)

const product = { id: 'p1', name: 'Arabica beans 250 g' }

describe('PriceForm', () => {
  const add = (
    <PriceForm
      product={product}
      today="2026-12-24"
      currency="SAR"
      lastPrice={{ amount: '44.00', currency: 'SAR' }}
    />
  )

  it('starts from today and the currency in use, and says the last price is kept', () => {
    show(add)
    fireEvent.click(screen.getByRole('button', { name: 'Add price to Arabica beans 250 g' }))
    expect(screen.getByLabelText(/^Price since/)).toHaveValue('2026-12-24')
    expect(screen.getByLabelText(/^Currency/)).toHaveValue('SAR')
    expect(screen.getByLabelText(/^Where you saw it/)).toHaveValue('')
    expect(screen.getByText(/The last price, SAR.44\.00, stays in the history\./)).toBeVisible()
  })

  it('saves in one form, closes and says it awaits review', async () => {
    actions.savePrice.mockResolvedValue({ status: 'saved', sent: true })
    show(add)
    fireEvent.click(screen.getByRole('button', { name: /^Add price/ }))
    type(/^Price$/, '46')
    fireEvent.change(screen.getByLabelText(/^Where you saw it/), { target: { value: 'flyer' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save price' }))
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Price saved. It is awaiting review.')
    )
    expect(screen.queryByLabelText(/^Price$/)).toBeNull()
    expect(sent(actions.savePrice)).toEqual({
      tenant: 'team-1',
      product_id: 'p1',
      amount: '46',
      currency: 'SAR',
      effective_from: '2026-12-24',
      source_kind: 'flyer',
      source_locator: ''
    })
  })

  it('keeps what was typed when a field is refused, and points at the field', async () => {
    actions.savePrice.mockResolvedValue({
      status: 'error',
      fields: { amount: 'invalid' },
      code: null
    })
    show(add)
    fireEvent.click(screen.getByRole('button', { name: /^Add price/ }))
    type(/^Price$/, 'forty')
    type(/^Link or note/, 'Olaya')
    fireEvent.click(screen.getByRole('button', { name: 'Save price' }))
    const field = await screen.findByLabelText(/^Price$/)
    await waitFor(() => expect(field).toHaveAttribute('aria-invalid', 'true'))
    expect(field).toHaveValue('forty')
    expect(field).toHaveAccessibleDescription(/Enter a price such as 44\.00/)
    expect(field).toHaveFocus()
    expect(screen.getByLabelText(/^Link or note/)).toHaveValue('Olaya')
  })

  it('says so when a price was saved but not sent for review', async () => {
    actions.savePrice.mockResolvedValue({ status: 'saved', sent: false })
    show(add)
    fireEvent.click(screen.getByRole('button', { name: /^Add price/ }))
    type(/^Price$/, '46')
    fireEvent.click(screen.getByRole('button', { name: 'Save price' }))
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent(/saved as a draft.*not sent for review/)
    )
  })

  it('does not invite a second save when the answer never came', async () => {
    actions.savePrice.mockResolvedValue({ status: 'error', fields: {}, code: 'unknown' })
    show(add)
    fireEvent.click(screen.getByRole('button', { name: /^Add price/ }))
    type(/^Price$/, '46')
    fireEvent.click(screen.getByRole('button', { name: 'Save price' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/may have been saved/)
  })

  it('edits an approved price with a reason', async () => {
    actions.savePrice.mockResolvedValue({ status: 'saved', sent: true })
    show(
      <PriceForm
        product={product}
        today="2026-12-24"
        currency="SAR"
        price={{
          id: 'pr1',
          amount: '44.00',
          currency: 'OMR',
          effective_from: '2026-10-01',
          source_kind: 'website',
          source_locator: 'https://najd.example',
          approved: true
        }}
      />
    )
    fireEvent.click(screen.getByRole('button', { name: /^Edit/ }))
    expect(screen.getByLabelText(/^Price$/)).toHaveValue('44.00')
    expect(screen.getByLabelText(/^Currency/)).toHaveValue('OMR')
    expect(screen.getByText(/go back to review/)).toBeVisible()
    type(/^Why you are changing it/, 'typo')
    fireEvent.click(screen.getByRole('button', { name: 'Save price' }))
    await waitFor(() => expect(actions.savePrice).toHaveBeenCalled())
    expect(sent(actions.savePrice)).toMatchObject({ id: 'pr1', reason: 'typo', amount: '44.00' })
  })
})

describe('ProductForm', () => {
  it('adds a product to its company', async () => {
    actions.saveProduct.mockResolvedValue({ status: 'saved', sent: true })
    show(
      <ProductForm company={{ id: 'c1', name: 'Najd Roasters' }} categories={['Coffee beans']} />
    )
    fireEvent.click(screen.getByRole('button', { name: 'Add product' }))
    type(/^Product name/, 'Drip bags')
    type(/^Product code/, 'NR-4')
    type(/^Category/, 'Coffee beans')
    fireEvent.click(screen.getByRole('button', { name: 'Save product' }))
    await waitFor(() => expect(actions.saveProduct).toHaveBeenCalled())
    expect(sent(actions.saveProduct)).toEqual({
      tenant: 'team-1',
      company_id: 'c1',
      name: 'Drip bags',
      sku: 'NR-4',
      category: 'Coffee beans'
    })
  })

  it('explains a code that is taken', async () => {
    actions.saveProduct.mockResolvedValue({ status: 'error', fields: { sku: 'taken' }, code: null })
    show(<ProductForm company={{ id: 'c1', name: 'Najd Roasters' }} categories={[]} />)
    fireEvent.click(screen.getByRole('button', { name: 'Add product' }))
    type(/^Product name/, 'Drip bags')
    type(/^Product code/, 'NR-1')
    fireEvent.click(screen.getByRole('button', { name: 'Save product' }))
    expect(await screen.findByText(/Another product of this company has this code/)).toBeVisible()
  })
})

describe('RemoveForm', () => {
  it('asks for a reason only when the record is approved', async () => {
    actions.removeRecord.mockResolvedValue({
      status: 'error',
      fields: { reason: 'required' },
      code: null
    })
    show(<RemoveForm kind="price" id="pr1" what="SAR 44.00" approved />)
    fireEvent.click(screen.getByRole('button', { name: 'Remove SAR 44.00' }))
    fireEvent.click(screen.getByRole('button', { name: 'Remove price' }))
    expect(await screen.findByText('Say why.')).toBeVisible()
    cleanup()
    show(<RemoveForm kind="price" id="pr1" what="SAR 44.00" approved={false} />)
    fireEvent.click(screen.getByRole('button', { name: 'Remove SAR 44.00' }))
    expect(screen.queryByLabelText(/reason|why/i)).toBeNull()
  })
})

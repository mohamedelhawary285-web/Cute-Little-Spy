import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { NextIntlClientProvider } from 'next-intl'
import type { ComponentProps } from 'react'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import en from '../../../../messages/en.json'

import { CampaignForm } from '../campaign-form'
import { Benefit, Dates, StatusTag } from '../campaign-text'
import { PromotionForm } from '../promotion-form'
import { RemoveForm } from '../remove-form'
import { show, standIns } from './helpers'

const router = vi.hoisted(() => ({ refresh: vi.fn() }))
const actions = vi.hoisted(() => ({
  saveCampaign: vi.fn(),
  saveOffer: vi.fn(),
  removeRecord: vi.fn()
}))
vi.mock('@/i18n/navigation', () => ({
  Link: (props: ComponentProps<'a'>) => <a {...props} />,
  useRouter: () => router
}))
vi.mock('@/lib/records/actions', () => actions)

const t = en.Records
const TODAY = '2026-12-24'
const company = { id: 'c1', name: 'Beta', isOwn: false }
const base = { company, channels: ['Outdoor'], today: TODAY, currency: 'SAR' }
const subjects = {
  campaigns: [{ id: 'k1', name: 'Winter' }],
  products: [{ id: 'p1', name: 'Beans' }],
  branches: [{ id: 'b1', name: 'Olaya' }],
  regions: [{ id: 'r1', name: 'Riyadh' }]
}
const type = (label: RegExp | string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
const press = (name: string) => fireEvent.click(screen.getByRole('button', { name }))
const sent = (action: 'saveCampaign' | 'saveOffer') =>
  Object.fromEntries(actions[action].mock.calls[0]![0] as FormData)

beforeAll(standIns)
beforeEach(() => {
  for (const action of Object.values(actions)) {
    action.mockReset().mockResolvedValue({ status: 'saved', sent: true, id: 'x' })
  }
})
afterEach(cleanup)

describe('CampaignForm', () => {
  it('adds a campaign that has no known end', async () => {
    show(<CampaignForm {...base} />)
    press(t.campaign.add)
    type(t.campaign.name, 'Winter')
    type(t.campaign.channel, 'Outdoor')
    expect(screen.getByLabelText(t.dates.start)).toHaveValue(TODAY)
    expect(screen.getByText(t.dates.endHint)).toBeVisible()
    press(t.campaign.save)
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(t.campaign.saved))
    expect(sent('saveCampaign')).toMatchObject({
      company_id: 'c1',
      name: 'Winter',
      channel: 'Outdoor',
      starts_on: TODAY,
      ends_on: '',
      spend_estimate: ''
    })
  })

  it('names both days when the end comes first, until one of them is put right', async () => {
    actions.saveCampaign.mockResolvedValue({
      status: 'error',
      code: null,
      fields: { ends_on: 'before' }
    })
    show(<CampaignForm {...base} />)
    press(t.campaign.add)
    type(t.dates.start, '2026-02-10')
    type(t.dates.end, '2026-01-20')
    press(t.campaign.save)
    const message = 'The last day, 20 Jan 2026, is before the first day, 10 Feb 2026.'
    expect(await screen.findByText(message)).toBeVisible()
    expect(screen.getByLabelText(t.dates.end)).toHaveAccessibleDescription(
      expect.stringContaining(message)
    )
    type(t.dates.end, '2026-02-20')
    expect(screen.queryByText(/is before the first day/)).toBeNull()
  })

  it('opens an approved campaign with everything it has, and asks why it changes', () => {
    const campaign = {
      id: 'k1',
      name: 'Winter',
      channel: 'Outdoor',
      objective: 'More visits',
      description: 'Two lines\nof text',
      starts_on: '2026-12-01',
      ends_on: '2027-01-15',
      spend_estimate: '25000',
      currency: 'JPY',
      approved: true
    }
    show(<CampaignForm {...base} campaign={campaign} />)
    press('Edit Winter')
    expect(screen.getByLabelText(t.dates.end)).toHaveValue('2027-01-15')
    expect(screen.getByLabelText(/Description/)).toHaveValue('Two lines\nof text')
    // A currency that is not in our list is still the one it has.
    expect(screen.getByLabelText(t.price.currency)).toHaveValue('JPY')
    expect(screen.getByText(t.approvedEdit)).toBeVisible()
  })
})

describe('PromotionForm', () => {
  it('starts in the campaign it is added to, with its days', async () => {
    const campaign = { id: 'k1', name: 'Winter', starts_on: '2026-12-01', ends_on: '2027-01-15' }
    show(<PromotionForm {...base} subjects={subjects} campaign={campaign} />)
    press('Add offer to Winter')
    type(t.offer.title, '20% off')
    expect(screen.queryByLabelText(t.offer.percent)).toBeNull()
    type(t.offer.saving, 'percent')
    type(t.offer.percent, '20')
    expect(screen.queryByLabelText(t.price.currency)).toBeNull()
    type(t.offer.product, 'p1')
    type(t.offer.area, 'branch:b1')
    press(t.offer.save)
    await waitFor(() => expect(actions.saveOffer).toHaveBeenCalled())
    expect(sent('saveOffer')).toMatchObject({
      campaign_id: 'k1',
      product_id: 'p1',
      area: 'branch:b1',
      mechanic: 'discount',
      value_kind: 'percent',
      value: '20',
      starts_on: '2026-12-01',
      ends_on: '2027-01-15'
    })
  })

  it('keeps what an offer names even when it cannot be listed', () => {
    const offer = {
      id: 'o1',
      title: 'Six off',
      mechanic: 'discount' as const,
      value: '6',
      value_kind: 'amount' as const,
      currency: 'SAR',
      campaign_id: null,
      product_id: 'gone',
      region_id: 'r1',
      location_id: null,
      starts_on: '2026-12-01',
      ends_on: null,
      approved: false
    }
    show(<PromotionForm {...base} subjects={subjects} offer={offer} />)
    press('Edit Six off')
    expect(screen.getByLabelText(t.offer.product)).toHaveValue('gone')
    expect(screen.getByLabelText(t.offer.area)).toHaveValue('region:r1')
    expect(screen.getByLabelText(t.offer.amount)).toHaveValue('6')
    expect(screen.getByLabelText(t.price.currency)).toHaveValue('SAR')
  })

  it('says why a campaign with offers cannot be removed', async () => {
    actions.removeRecord.mockResolvedValue({
      status: 'error',
      fields: {},
      code: 'campaignInUse'
    })
    show(<RemoveForm kind="campaign" id="k1" what="Winter" approved={false} />)
    press('Remove Winter')
    press(t.campaign.remove)
    expect(await screen.findByText(t.errors.campaignInUse)).toBeVisible()
  })
})

describe('the words for days and offers', () => {
  const text = (ui: React.ReactNode) =>
    render(
      <NextIntlClientProvider locale="en" messages={en}>
        {ui}
      </NextIntlClientProvider>
    ).container.textContent

  it('say that no end is known, and never call the last day ended', () => {
    const open = { starts_on: '2026-11-10', ends_on: null }
    expect(text(<Dates record={open} today={TODAY} />)).toBe('Since 10 Nov 2026, no known end')
    const later = { starts_on: '2027-02-15', ends_on: null }
    expect(text(<Dates record={later} today={TODAY} />)).toBe('From 15 Feb 2027, no known end')
    const last = { starts_on: '2026-11-10', ends_on: TODAY }
    expect(text(<StatusTag record={last} today={TODAY} />)).toBe('Running now')
  })

  it('say what an offer gives', () => {
    const offer = (o: object) => ({
      mechanic: 'discount' as const,
      value: null,
      value_kind: null,
      currency: null,
      ...o
    })
    expect(text(<Benefit offer={offer({ value: '12.5000', value_kind: 'percent' })} />)).toBe(
      '12.5% off'
    )
    expect(
      text(<Benefit offer={offer({ value: '6', value_kind: 'amount', currency: 'SAR' })} />)
    ).toMatch(/6\.00.*off/)
    expect(text(<Benefit offer={offer({ mechanic: 'gift' })} />)).toBe('Gift')
  })
})

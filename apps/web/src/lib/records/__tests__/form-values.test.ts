import { describe, expect, it } from 'vitest'

import {
  readBranch,
  readCampaign,
  readOffer,
  readPicture,
  readPrice,
  readProduct
} from '../form-values'

const ID = '11111111-1111-4111-8111-111111111111'
const OTHER = '22222222-2222-4222-8222-222222222222'

const form = (values: Record<string, string>) => {
  const data = new FormData()
  for (const [name, value] of Object.entries(values)) data.set(name, value)
  return data
}
const price = { amount: '44', currency: 'SAR', effective_from: '2026-12-01' }
const offer = { title: 'Two for one', mechanic: 'discount', starts_on: '2026-12-01' }

describe('the record a form is about', () => {
  it('is the parent for a new record and the record itself for a change', () => {
    expect(readPrice(form({ ...price, product_id: ID }))).toMatchObject({ target: { parent: ID } })
    expect(
      readPrice(form({ ...price, id: OTHER, product_id: ID, reason: ' typo ' }))
    ).toMatchObject({ target: { id: OTHER, reason: 'typo' } })
  })

  it.each<Record<string, string>>([
    {},
    { product_id: '../companies' },
    { id: 'x', product_id: ID }
  ])('refuses an id that is not one: %j', (ids) => {
    expect(readPrice(form({ ...price, ...ids }))).toEqual({
      status: 'error',
      fields: {},
      code: 'failed'
    })
  })
})

describe('what is wrong with each field', () => {
  it('names every field at once', () => {
    expect(readPrice(form({ amount: '44,5', currency: 'riyal' }))).toMatchObject({
      fields: { amount: 'invalid', currency: 'invalid', effective_from: 'invalid' }
    })
    expect(readProduct(form({ company_id: ID }))).toMatchObject({
      fields: { name: 'required', sku: 'required' }
    })
  })

  it('needs a currency only with a spend', () => {
    const campaign = { company_id: ID, name: 'Summer', channel: 'TV', starts_on: '2026-12-01' }
    expect(readCampaign(form(campaign))).toMatchObject({
      body: { spend_estimate: null, currency: null, ends_on: null }
    })
    expect(readCampaign(form({ ...campaign, spend_estimate: '10' }))).toMatchObject({
      fields: { currency: 'invalid' }
    })
  })

  it('refuses an end before the start', () => {
    expect(readOffer(form({ ...offer, company_id: ID, ends_on: '2026-11-30' }))).toMatchObject({
      fields: { ends_on: 'before' }
    })
  })

  it('needs words for a picture', () => {
    expect(readPicture(form({ id: ID }))).toMatchObject({ fields: { alt_text: 'required' } })
  })
})

describe('a branch', () => {
  const branch = { company_id: ID, name: 'Olaya', region_id: OTHER }

  it('is on the map only with both coordinates in range', () => {
    expect(readBranch(form({ ...branch, lat: '24.7', lng: '46.6' }))).toMatchObject({
      body: { lat: 24.7, long: 46.6 }
    })
    const wrong: Array<Record<string, string>> = [{ lat: '24.7' }, { lat: '91', lng: '46.6' }]
    for (const half of wrong) {
      expect(readBranch(form({ ...branch, ...half }))).toMatchObject({
        body: { lat: null, long: null }
      })
    }
  })
})

describe('an offer', () => {
  it('takes a region or a branch from one list', () => {
    expect(readOffer(form({ ...offer, company_id: ID, area: `branch:${OTHER}` }))).toMatchObject({
      body: { region_id: null, location_id: OTHER }
    })
    expect(readOffer(form({ ...offer, company_id: ID, area: 'region:all' }))).toMatchObject({
      code: 'failed'
    })
  })

  it.each([
    [{ value_kind: 'percent', value: '101' }, { value: 'percent' }],
    [{ value_kind: 'amount', value: '0', currency: 'SAR' }, { value: 'invalid' }],
    [{ value_kind: 'amount', value: '5' }, { currency: 'invalid' }]
  ])('checks its value: %j', (value, fields) => {
    expect(readOffer(form({ ...offer, company_id: ID, ...value }))).toMatchObject({ fields })
  })

  it('has no value without a kind', () => {
    expect(readOffer(form({ ...offer, company_id: ID, value: '5' }))).toMatchObject({
      body: { value: null, value_kind: null, currency: null }
    })
  })
})

import { randomUUID } from 'node:crypto'

import { test } from '@e2e-dev/web'
import { expect } from 'e2e'

/**
 * The heart of the product (spec 015 US12): an analyst records a price seen at
 * a competitor, and a reviewer decides about it before it counts. Data and
 * sign-in are made up: see app-server.mjs.
 */
test.describe('recording a competitor price', { tags: ['products'] }, () => {
  const LIST = '/en/app/competitors/22222222-2222-2222-2222-222222222222/products'
  const PRODUCT_ID = 'aaaaaaaa-0000-4000-8000-000000000002'
  const other = 'Arabica beans'
  const product = 'Cold brew'
  const waiting = 'Awaiting review'

  test.beforeEach(async ({ app, browser }) => {
    // A team of its own, so that no test sees what another one saved.
    await browser.setCookies([
      { url: app.baseUrl!, name: 'active-tenant', value: `analyst-${randomUUID()}` }
    ])
    await app.open(LIST)
  })

  test('sends a new price to review and keeps the approved one', async ({ agent, app, screen }) => {
    const row = screen.getByRole('row').filter({ hasText: product })
    const otherRow = screen.getByRole('row').filter({ hasText: other })
    await row.waitFor()

    // The second product of the list.
    await agent.act(
      'Record a new price of {amount} SAR for the product {product}, seen during a store visit, and save it',
      { params: { amount: '46', product } }
    )

    // The list: this product waits for its reviewer, and the first one does not.
    await row.filter({ hasText: waiting }).waitFor()
    await otherRow.filter({ hasText: 'SAR 44.00' }).filter({ hasNotText: waiting }).waitFor()

    // Opened afresh, so that this is what was saved.
    await app.open(`${LIST}/${PRODUCT_ID}`)
    await expect(screen.getByRole('region', 'Not approved yet')).toContainText('SAR 46.00')
    // Row 0 is the header, and the newest approved price comes next.
    await expect(
      screen.getByRole('table', 'Every approved price').getByRole('row').nth(1)
    ).toContainText('SAR 12.50')
  })
})

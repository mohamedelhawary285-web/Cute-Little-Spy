import { test } from '@e2e-dev/web'
import { expect, unique } from 'e2e'

import { invitation, newAddress } from '../e2e-prod/invitations'
import {
  linkIn,
  mailsTo,
  makeTeam,
  member,
  region,
  removeTeamOf,
  roleOf,
  signIn,
  type Team
} from './team'

/**
 * Steps 3 to 6 of `specs/002-invitations-and-members/quickstart.md`, "By hand":
 * an AI agent uses the pages as a person does, against the real API.
 */
test.describe('inviting people to a team', { tags: ['invitations'] }, () => {
  const NEW_PASSWORD = 'walk-through-2026'
  let team: Team

  test.beforeEach(async ({ app, browser, screen }) => {
    team = makeTeam()
    await signIn({ app, browser, screen }, member(team, 'owner', 'Olivia Owner'))
    await app.open('/en/app/admin/invitations')
  })
  test.afterEach(async () => removeTeamOf(team))

  test('an invitation in Arabic arrives as an Arabic email', async ({ agent, screen }) => {
    const email = newAddress('walk')

    await agent.act(
      'Invite {email} as an Analyst, choose Arabic as the language of the email, and send the invitation',
      { params: { email: unique(email) } }
    )

    const row = screen.getByRole('row').filter({ hasText: email })
    await row.filter({ hasText: 'Pending' }).filter({ hasText: 'Analyst' }).waitFor()
    await expect.poll(async () => (await mailsTo(email)).length).toBe(1)
    const [mail] = await mailsTo(email)
    expect(mail!.Subject).toBe(`تدعوك ${team.name} إلى LCCS`)
    expect(mail!.HTML).toContain('dir="rtl"')
    expect(linkIn(mail)).toMatch(/^\/ar\/invite\/accept#token=/)
  })

  test('after sending again, only the new link lets the person join', async ({
    agent,
    app,
    browser,
    screen
  }) => {
    const email = newAddress('walk')
    const first = `/en/invite/accept#token=${invitation(email, 'en', team.slug)}`
    await app.open('/en/app/admin/invitations')

    await agent.act('Send the pending invitation of {email} again', {
      params: { email: unique(email) }
    })
    await screen.getByText(/The earlier link no longer works\.$/).waitFor()
    await expect.poll(async () => (await mailsTo(email)).length).toBe(1)
    const second = linkIn((await mailsTo(email))[0])

    // The invited person, on a device of their own.
    await browser.clearCookies()
    await app.open(first)
    await screen.getByText('This invitation cannot be used').waitFor()
    await app.open('/en/sign-in')
    await app.open(second)
    await agent.act(
      'Accept the invitation as {name}, with the email {email} and the password {password}',
      { params: { name: 'Nora New', email: unique(email), password: NEW_PASSWORD } }
    )

    await browser.waitForURL(/\/en\/app$/)
    await screen.getByRole('navigation', 'Main').waitFor()
    expect(roleOf(team, email)).toBe('viewer')
  })

  test('a Field Supervisor invited for one region finds it in My area', async ({
    agent,
    app,
    browser,
    screen
  }) => {
    const email = newAddress('walk')
    region(team, 'Harbour side', 'جانب الميناء')
    region(team, 'Old town', 'البلدة القديمة')
    await app.open('/en/app/admin/invitations')

    await agent.act(
      'Invite {email} as a Field Supervisor for the region {region} only, and send the invitation',
      { params: { email: unique(email), region: 'Harbour side' } }
    )
    await screen.getByRole('row').filter({ hasText: email }).waitFor()
    await expect.poll(async () => (await mailsTo(email)).length).toBe(1)
    await browser.clearCookies()
    await app.open(linkIn((await mailsTo(email))[0]))
    await agent.act(
      'Accept the invitation as {name}, with the email {email} and the password {password}',
      { params: { name: 'Sami Supervisor', email: unique(email), password: NEW_PASSWORD } }
    )

    await browser.waitForURL(/\/en\/app\/my-area$/)
    await screen.getByText('You cover one region.').waitFor()
    await expect(screen.getByRole('main')).toContainText('Harbour side')
    await expect(screen.getByRole('main')).not.toContainText('Old town')
  })
})

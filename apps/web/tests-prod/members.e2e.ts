import { readFile } from 'node:fs/promises'

import { test } from '@e2e-dev/web'
import { expect } from 'e2e'

import { mailsTo, makeTeam, member, region, removeTeamOf, roleOf, signIn, type Team } from './team'

/**
 * Steps 7, 9 and 10 of `specs/002-invitations-and-members/quickstart.md`, "By
 * hand": an AI agent uses the pages as a person does, against the real API.
 */
test.describe('looking after the members', { tags: ['members'] }, () => {
  let team: Team
  let owner: string

  test.beforeEach(async () => {
    team = makeTeam()
    owner = member(team, 'owner', 'Olivia Owner')
  })
  test.afterEach(async () => removeTeamOf(team))

  test('a new role counts at the next click of somebody who is signed in', async ({
    agent,
    app,
    browser,
    screen
  }) => {
    const supervisor = member(team, 'field_supervisor', 'Sami Supervisor')
    await signIn({ app, browser, screen }, supervisor)
    await browser.waitForURL(/\/my-area$/)
    const theirs = await browser.cookies()
    await signIn({ app, browser, screen }, owner)
    await app.open('/en/app/admin/members')

    await agent.act('Change the role of {person} to Analyst and confirm it', {
      params: { person: 'Sami Supervisor' }
    })
    await screen.getByText(/is now Analyst\.$/).waitFor()

    // Back in the supervisor's browser, which has not signed in again.
    await browser.clearCookies()
    await browser.setCookies(theirs)
    // An Analyst may read the members; a Field Supervisor may not.
    await app.open('/en/app/admin/members')
    await expect(screen.getByRole('heading', 'Members')).toBeVisible()
    await expect(screen.getByRole('table')).toContainText('Olivia Owner')
    await expect(screen.getByRole('navigation', 'Main')).not.toContainText('My area')
  })

  test('handing over ownership swaps the roles and tells both people', async ({
    agent,
    app,
    browser,
    screen
  }) => {
    const next = member(team, 'admin', 'Adam Admin')
    await signIn({ app, browser, screen }, owner)
    await app.open('/en/app/admin/members')

    await agent.act('Hand over the ownership of the team to {person} and confirm it', {
      params: { person: 'Adam Admin' }
    })

    await screen.getByText(/is now the Owner, and you are an Admin\.$/).waitFor()
    expect([roleOf(team, next), roleOf(team, owner)]).toEqual(['owner', 'admin'])
    await expect.poll(async () => (await mailsTo(next)).length).toBe(1)
    await expect.poll(async () => (await mailsTo(owner)).length).toBe(1)
  })

  test('the downloaded activity log has the chosen entries in readable Arabic', async ({
    agent,
    app,
    browser,
    screen
  }) => {
    const admin = member(team, 'admin', 'ليلى المديرة')
    region(team, 'Harbour side', 'جانب الميناء')
    await signIn({ app, browser, screen }, admin)
    await app.open('/en/app/admin/invitations')
    await agent.act('Invite {email} as a Viewer and send the invitation', {
      params: { email: 'guest@walk.example' }
    })
    await screen.getByRole('row').filter({ hasText: 'guest@walk.example' }).waitFor()
    await app.open('/en/app/admin/audit')

    await agent.act('Show only what happened with Invitations')
    await browser.waitForURL(/\/audit\?/)
    const file = await browser.waitForDownload(() =>
      screen.getByRole('link', 'Download for Excel').click()
    )

    const text = await readFile(file.absolutePath, 'utf8')
    // Excel reads the Arabic correctly only with this mark in front.
    expect(text.charCodeAt(0)).toBe(0xfeff)
    const [, ...rows] = text.trimEnd().split('\r\n')
    expect(rows).toHaveLength(1)
    expect(rows[0]).toContain('invitation.created')
    expect(rows[0]).toContain('ليلى المديرة')
  })
})

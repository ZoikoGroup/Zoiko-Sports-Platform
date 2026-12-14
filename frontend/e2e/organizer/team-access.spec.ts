// Team & Access. Live: the signed-in member's role and permissions (the session), the competition
// filter (GET /api/v1/competitions/, backend P5.6) and Recent Access Activity (GET /api/v1/activity/,
// P4.4). Members, permission groups, invitations and access reviews are Team & Access (backend
// P12.3), not built yet: they show their "not connected" state and actions report that they
// aren't available. Nothing is invented.
//
// The e2e backend runs seed_demo: organizer@zoikosports.test is a Competition director of
// "Riverside Invitational", a role that can see the team but not invite or change access.
import { expect, test, type Page } from '@playwright/test'
import { expectUnknown, NOT_AVAILABLE_ACTION, openNavigation, signInAsOrganizer } from './helpers'

async function openTeam(page: Page) {
  await page.goto('/organizer/team-access')
  await expect(page.getByRole('heading', { level: 1, name: 'Team & Access' })).toBeVisible()
}

/** Adds permissions to the signed-in session, as a role that manages access would have. */
async function grant(page: Page, ...permissions: string[]) {
  await page.route(/\/api\/v1\/auth\/session\/$/, async (route) => {
    const response = await route.fetch()
    const session = await response.json()
    if (session.authenticated) session.permissions = [...new Set([...session.permissions, ...permissions])]
    await route.fulfill({ response, json: session })
  })
}

test.describe('team & access', () => {
  test('opens from the sidebar, shows the layout and invents no figures', async ({ page }) => {
    await signInAsOrganizer(page)
    const nav = await openNavigation(page)
    await nav.getByRole('link', { name: 'Team & Access' }).click()
    await expect(page).toHaveURL(/\/organizer\/team-access$/)
    await expect(page).toHaveTitle('Team & Access · Organizer · Zoiko Sports')
    await expect(page.getByText('Global Competition Operations / Dashboard 09')).toBeVisible()
    await expect(page.getByTestId('not-connected')).toBeVisible()

    for (const figure of ['members', 'pendingInvitations', 'reviewsDue', 'groups']) {
      await expectUnknown(page, `ta-figure-${figure}`)
    }
    await expect(page.getByTestId('ta-figure-reviewsDue')).toContainText('Access Reviews Due')

    // Every card says what it is waiting for instead of claiming "none".
    await expect(page.getByTestId('ta-directory-empty')).toContainText('Your team members, their roles and access appear when Team & Access is connected.')
    await expect(page.getByTestId('ta-member-row')).toHaveCount(0)
    await expect(page.getByTestId('ta-pending')).toContainText('Access requests, expiring access and invitations to approve appear when Team & Access is connected.')
    await expect(page.getByTestId('ta-request')).toHaveCount(0)
    await expect(page.getByTestId('ta-groups')).toContainText('Permission groups and their members appear when Team & Access is connected.')
    await expect(page.getByTestId('ta-group')).toHaveCount(0)
    await expect(page.getByTestId('ta-access-reviews')).toContainText('Not available')

    // Live: the competition filter lists the organizer's real competitions.
    const directory = page.getByTestId('ta-directory')
    const competition = directory.getByRole('combobox', { name: 'Competition' })
    await expect(competition).toBeEnabled()
    await expect(competition.locator('option')).toContainText(['All Competitions', 'Riverside Invitational Cup'])
    // Roles and groups come from Team & Access, so their filters wait for it.
    await expect(directory.getByRole('combobox', { name: 'Role' })).toBeDisabled()
    await expect(directory.getByRole('combobox', { name: 'Permission group' })).toBeDisabled()
    await expect(directory.getByRole('combobox', { name: 'Status' }).locator('option')).toHaveText(['All Statuses', 'Active', 'Invited', 'Suspended'])

    // Live: the session's role and what it allows.
    await expect(page.getByTestId('ta-you')).toContainText('You act as Competition director for Riverside Invitational.')
    await expect(page.getByTestId('ta-you')).toContainText('Your role can see the team.')
    // Live: the activity feed answers (the demo seed may have no access entries yet).
    await expect(page.getByTestId('ta-activity-status')).toHaveText(/^(Updated .+ ago|Updated now|No access changes yet)$/)

    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(overflow).toBe(0)
  })

  test('"Invite Team Member" explains when the role cannot invite', async ({ page }) => {
    await signInAsOrganizer(page)
    await openTeam(page)
    await page.getByRole('button', { name: 'Invite Team Member' }).click()
    const dialog = page.getByRole('dialog', { name: 'Invite Team Member' })
    await expect(dialog.getByTestId('ta-role-notice')).toContainText("Your role, Competition director, can't invite people to Riverside Invitational.")
    await expect(dialog.getByLabel('Email address')).toHaveCount(0)
    await dialog.getByRole('button', { name: 'Close' }).first().click()
    await expect(dialog).toBeHidden()
  })

  test('with invitation rights, the form validates and reports that invitations are not available yet', async ({ page }) => {
    await grant(page, 'invitation.manage')
    await signInAsOrganizer(page)
    await openTeam(page)
    await expect(page.getByTestId('ta-you')).toContainText('Your role can see the team and invite people.')
    await page.getByRole('button', { name: 'Invite Team Member' }).click()
    const dialog = page.getByRole('dialog', { name: 'Invite Team Member' })
    await expect(dialog.getByLabel('Email address')).toBeFocused()
    await dialog.getByRole('button', { name: 'Send Invitation' }).click()
    await expect(dialog.getByText('Enter the email address to send the invitation to.')).toBeVisible()
    await expect(dialog.getByLabel('Email address')).toBeFocused()

    // The role list is the server's catalogue, so it waits for Team & Access.
    await expect(dialog.getByLabel('Role')).toBeDisabled()
    // The competitions are the organizer's real ones.
    await expect(dialog.getByRole('checkbox', { name: 'Riverside Invitational Cup' })).toBeVisible()

    await dialog.getByLabel('Email address').fill('new.member@example.test')
    await dialog.getByRole('checkbox', { name: 'Riverside Invitational Cup' }).check()
    await dialog.getByRole('button', { name: 'Send Invitation' }).click()
    await expect(dialog.getByRole('alert')).toContainText(NOT_AVAILABLE_ACTION)
    await dialog.getByRole('button', { name: 'Cancel' }).click()
    await expect(dialog).toBeHidden()
    await expect(page.getByTestId('ta-member-row')).toHaveCount(0)
  })

  test('"Review Access" goes to the pending approvals; "All Tasks" opens the Action Center', async ({ page }) => {
    await signInAsOrganizer(page)
    await openTeam(page)
    await page.getByRole('button', { name: 'Review Access' }).first().click()
    await expect(page.getByRole('heading', { name: 'Pending Access & Approvals' })).toBeFocused()
    await page.getByTestId('ta-pending').getByRole('link', { name: 'All Tasks' }).click()
    await expect(page).toHaveURL(/\/organizer\/action-center$/)
  })

  test('Recent Access Activity lists only invitation and membership entries of the feed', async ({ page }) => {
    await signInAsOrganizer(page)
    const recent = new Date(Date.now() - 5 * 60_000).toISOString()
    await page.route(/\/api\/v1\/activity\/\?page_size=100$/, (route) =>
      route.fulfill({
        json: {
          next: null,
          previous: null,
          results: [
            { id: 'a1', occurred_at: recent, kind: 'invitation.accepted', summary: 'Test Person joined Riverside Invitational as Organizer coordinator.' },
            { id: 'a2', occurred_at: recent, kind: 'readiness.update_requested', summary: 'Not an access entry.' },
          ],
        },
      }),
    )
    await openTeam(page)
    await expect(page.getByTestId('ta-activity-status')).toHaveText('Updated 5 min ago')
    await page.getByTestId('ta-access-activity').getByRole('button').click()
    const dialog = page.getByRole('dialog', { name: 'Recent Access Activity' })
    await expect(dialog.getByTestId('ta-activity-list').locator('li')).toHaveCount(1)
    await expect(dialog).toContainText('Test Person joined Riverside Invitational as Organizer coordinator.')
    await expect(dialog).not.toContainText('Not an access entry.')
    await page.keyboard.press('Escape')
    await expect(dialog).toBeHidden()
  })

  test('the competition filter says so when competitions cannot be loaded', async ({ page }) => {
    await signInAsOrganizer(page)
    await page.route(/\/api\/v1\/competitions\/\?page_size=100$/, (route) =>
      route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ error: { code: 'server_error', message: 'Something went wrong on our side. Please try again.' } }) }),
    )
    await openTeam(page)
    const competition = page.getByTestId('ta-directory').getByRole('combobox', { name: 'Competition' })
    await expect(competition).toBeDisabled()
    await expect(competition).toHaveAttribute('title', 'Your competitions could not be loaded')
  })

  test('the page renders in the dark theme', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('zs.theme', 'dark'))
    await signInAsOrganizer(page)
    await openTeam(page)
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    const channels = (css: string) => (css.match(/\d+(\.\d+)?/g) ?? []).slice(0, 4).map(Number)
    const card = await page.getByTestId('ta-groups').evaluate((el) => getComputedStyle(el).backgroundColor)
    const title = await page.getByRole('heading', { name: 'Permission Groups' }).evaluate((el) => getComputedStyle(el).color)
    const [r, g, b, alpha = 1] = channels(card)
    expect(alpha).toBeGreaterThan(0.5)
    expect(Math.max(r, g, b)).toBeLessThan(80)
    expect(Math.min(...channels(title).slice(0, 3))).toBeGreaterThan(180)
  })
})

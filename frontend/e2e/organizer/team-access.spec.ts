// Team & Access (backend P12.16, D-053). Live: members and open invitations, roles as permission
// groups, the roles the signed-in member may give (GET /api/v1/organizer/team-access/), inviting,
// withdrawing, changing roles and ending access, the competition filter (P5.6) and Recent Access
// Activity (the activity feed, P4.4). Access requests and reviews wait for P12.3 (C03).
//
// The e2e backend runs seed_demo: organizer@zoikosports.test holds the organizer lead roles of
// "Riverside Invitational" (sees the team, changes nothing); access@zoikosports.test is its owner and
// access administrator (invites, changes roles, ends access). Roles: Doc 08 (D-058).
import { expect, test, type Page } from '@playwright/test'
import { invitationLinkFromEmail } from '../mail'
import { manage } from '../manage'
import { expectUnknown, openNavigation, signIn, signInAsOrganizer } from './helpers'

const unique = (prefix: string) => `${prefix}-${Date.now()}-${Math.floor(Math.random() * 1e6)}`

async function openTeam(page: Page) {
  await page.goto('/organizer/team-access')
  await expect(page.getByRole('heading', { level: 1, name: 'Team & Access' })).toBeVisible()
}

async function signInAsAccessManager(page: Page) {
  await page.goto('/login')
  await signIn(page, 'access@zoikosports.test')
  await expect(page).toHaveURL(/\/organizer\/overview$/)
}

/** The directory row of one person, found through the directory's search. */
async function findRow(page: Page, text: string) {
  await page.getByTestId('ta-directory').getByRole('searchbox').fill(text)
  return page.getByTestId('ta-member-row').filter({ hasText: text })
}

/** A Riverside Invitational member made directly in the e2e backend (as an operator would). */
function makeMember(email: string, name: string, role: string) {
  manage(
    'shell',
    '-c',
    [
      'from accounts.models import User',
      'from organizations.models import Organization',
      'from organizations.services import grant_membership',
      `user = User.objects.create_user(${JSON.stringify(email)}, None, full_name=${JSON.stringify(name)})`,
      `grant_membership(user=user, organization=Organization.objects.get(name="Riverside Invitational"), role=${JSON.stringify(role)})`,
    ].join('; '),
  )
}

test.describe('team & access', () => {
  test('opens from the sidebar and shows the live team to a member who may only see it', async ({ page }) => {
    await signInAsOrganizer(page)
    const nav = await openNavigation(page)
    await nav.getByRole('link', { name: 'Team & Access' }).click()
    await expect(page).toHaveURL(/\/organizer\/team-access$/)
    await expect(page).toHaveTitle('Team & Access · Organizer · Zoiko Sports')
    await expect(page.getByText('Global Competition Operations / Dashboard 09')).toBeVisible()
    await expect(page.getByTestId('not-connected')).toHaveCount(0)

    // Live figures; access reviews don't exist yet, so that one stays unknown.
    for (const figure of ['members', 'pendingInvitations', 'groups']) {
      await expect(page.getByTestId(`ta-figure-${figure}`).locator('.org-ta-figure__value')).toHaveText(/^\d+$/)
    }
    await expectUnknown(page, 'ta-figure-reviewsDue')

    // The seeded members of Riverside Invitational, with their roles as permission groups.
    const organizer = await findRow(page, 'Olivia Organizer')
    await expect(organizer).toContainText('Competition manager')
    await expect(organizer).toContainText('Active')
    await page.getByTestId('ta-directory').getByRole('searchbox').fill('')
    await expect(page.getByTestId('ta-group').filter({ hasText: 'Access administrator' })).toBeVisible()
    await expect(page.getByTestId('ta-pending')).toContainText('Nothing is waiting for a decision.')

    const directory = page.getByTestId('ta-directory')
    await expect(directory.getByRole('combobox', { name: 'Competition' }).locator('option')).toContainText(['All Competitions', 'Riverside Invitational Cup'])
    await expect(directory.getByRole('combobox', { name: 'Role' })).toBeEnabled()
    await expect(directory.getByRole('combobox', { name: 'Permission group' })).toBeEnabled()

    // A competition manager sees the team but changes nothing.
    await expect(page.getByTestId('ta-you')).toContainText('You act as Competition manager for Riverside Invitational.')
    await expect(page.getByTestId('ta-you')).toContainText('Your role can see the team.')
    await (await findRow(page, 'Avery Access')).getByRole('button', { name: 'Details for Avery Access' }).click()
    const drawer = page.getByTestId('ta-drawer')
    await expect(drawer).toContainText('Your role can see this member but not change their access.')
    await expect(drawer.getByRole('button', { name: 'Remove access' })).toHaveCount(0)
    await expect(drawer.getByLabel('Change role')).toHaveCount(0)
    await page.keyboard.press('Escape')

    await expect(page.getByTestId('ta-activity-status')).toHaveText(/^(Updated .+ ago|Updated now|No access changes yet)$/)
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(overflow).toBe(0)
  })

  test('"Invite Team Member" explains when the role cannot invite', async ({ page }) => {
    await signInAsOrganizer(page)
    await openTeam(page)
    await page.getByRole('button', { name: 'Invite Team Member' }).click()
    const dialog = page.getByRole('dialog', { name: 'Invite Team Member' })
    await expect(dialog.getByTestId('ta-role-notice')).toContainText("Your role, Competition manager, can't invite people to Riverside Invitational.")
    await expect(dialog.getByLabel('Email address')).toHaveCount(0)
    await dialog.getByRole('button', { name: 'Close' }).first().click()
    await expect(dialog).toBeHidden()
  })

  test('an access manager invites someone by email, then withdraws the invitation', async ({ page }) => {
    await signInAsAccessManager(page)
    await openTeam(page)
    await expect(page.getByTestId('ta-you')).toContainText('Your role can see the team, invite people and change access.')
    await page.getByRole('button', { name: 'Invite Team Member' }).click()
    const dialog = page.getByRole('dialog', { name: 'Invite Team Member' })
    await expect(dialog.getByLabel('Email address')).toBeFocused()
    await dialog.getByRole('button', { name: 'Send Invitation' }).click()
    await expect(dialog.getByText('Enter the email address to send the invitation to.')).toBeVisible()

    // The server's roles; a role that manages access is never offered (D-053).
    const role = dialog.getByLabel('Role')
    await expect(role.locator('option')).toHaveText(['Choose a role', 'Competition manager', 'Event lead', 'Event participant', 'Organization viewer', 'Readiness reviewer', 'Schedule reviewer'])
    await expect(dialog.getByTestId('ta-invite-scope')).toContainText('the role covers every competition of the organization')

    const name = unique('Ines Invitee')
    const email = `${unique('invitee')}@example.com`
    await dialog.getByLabel('Email address').fill(email)
    await dialog.getByLabel('Name (optional)').fill(name)
    await role.selectOption({ label: 'Competition manager' })
    await dialog.getByLabel('Message (optional)').fill('Welcome to the operations team.')
    await dialog.getByRole('button', { name: 'Send Invitation' }).click()
    await expect(dialog).toBeHidden()

    // The email carries the single-use link and the note; the directory shows the invitation.
    const link = await invitationLinkFromEmail(email)
    const row = await findRow(page, name)
    await expect(row).toContainText('Competition manager')
    await expect(row).toContainText('Invited')

    await row.getByRole('button', { name: `Details for ${name}` }).click()
    const drawer = page.getByTestId('ta-drawer')
    await expect(drawer).toContainText('Invitation expires')
    await drawer.getByRole('button', { name: 'Withdraw invitation' }).click()
    await drawer.getByRole('button', { name: 'Withdraw invitation' }).click()
    await expect(drawer).toBeHidden()
    await expect(row).toHaveCount(0)

    // The withdrawn link no longer works.
    await page.goto(link)
    await expect(page.getByText(/isn't valid/)).toBeVisible()
  })

  test("an access manager changes a member's role and ends their access", async ({ page }) => {
    const name = unique('Maya Member')
    makeMember(`${unique('member')}@example.com`, name, 'comp_manager')
    await signInAsAccessManager(page)
    await openTeam(page)

    const row = await findRow(page, name)
    await expect(row).toContainText('Competition manager')
    await row.getByRole('button', { name: `Details for ${name}` }).click()
    const drawer = page.getByTestId('ta-drawer')
    await drawer.getByLabel('Change role').selectOption({ label: 'Event participant' })
    await drawer.getByRole('button', { name: 'Save role' }).click()
    await expect(drawer).toBeHidden()
    await expect(row).toContainText('Event participant')

    await row.getByRole('button', { name: `Details for ${name}` }).click()
    await drawer.getByRole('button', { name: 'Remove access' }).click()
    await expect(drawer).toContainText(`End ${name}'s access? It stops at once.`)
    await drawer.getByRole('button', { name: 'Remove access' }).click()
    await expect(drawer).toBeHidden()
    await expect(row).toHaveCount(0)
  })

  test('an access manager cannot change their own access', async ({ page }) => {
    await signInAsAccessManager(page)
    await openTeam(page)
    await (await findRow(page, 'Avery Access')).getByRole('button', { name: 'Details for Avery Access' }).click()
    const drawer = page.getByTestId('ta-drawer')
    await expect(drawer).toContainText("This is you: you can't change your own access here.")
    await expect(drawer.getByRole('button', { name: 'Remove access' })).toHaveCount(0)
    await expect(drawer.getByLabel('Change role')).toHaveCount(0)
  })

  test('"Review Access" goes to the pending approvals; "All Tasks" opens the Action Center', async ({ page }) => {
    await signInAsOrganizer(page)
    await openTeam(page)
    await page.getByRole('button', { name: 'Review Access' }).first().click()
    await expect(page.getByRole('heading', { name: 'Pending Access & Approvals' })).toBeFocused()
    await page.getByTestId('ta-pending').getByRole('link', { name: 'All Tasks' }).click()
    await expect(page).toHaveURL(/\/organizer\/action-center$/)
  })

  test('Recent Access Activity asks the feed for access entries only', async ({ page }) => {
    await signInAsOrganizer(page)
    const recent = new Date(Date.now() - 5 * 60_000).toISOString()
    // The server filters by kind (P4.6): the stub answers only the filtered request.
    await page.route(/\/api\/v1\/activity\/\?kind=invitation&kind=membership&kind=organization&page_size=100$/, (route) =>
      route.fulfill({
        json: {
          next: null,
          previous: null,
          results: [
            { id: 'a1', occurred_at: recent, kind: 'invitation.accepted', summary: 'Test Person joined Riverside Invitational as Competition manager.' },
          ],
        },
      }),
    )
    await openTeam(page)
    await expect(page.getByTestId('ta-activity-status')).toHaveText('Updated 5 min ago')
    await page.getByTestId('ta-access-activity').getByRole('button').click()
    const dialog = page.getByRole('dialog', { name: 'Recent Access Activity' })
    await expect(dialog.getByTestId('ta-activity-list').locator('li')).toHaveCount(1)
    await expect(dialog).toContainText('Test Person joined Riverside Invitational as Competition manager.')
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

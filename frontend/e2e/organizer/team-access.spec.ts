// Team & Access (backend P12.16, P12.3, D-058). Live: members and open invitations, roles as
// permission groups, the roles the signed-in member may give (GET /api/v1/organizer/team-access/),
// inviting with one or more roles, withdrawing, changing roles and ending access, access requests
// (a privileged grant waits for a second owner, members ask for roles), ownership transfer, the
// password step-up, the competition filter (P5.6) and Recent Access Activity (the activity feed, P4.4).
//
// The e2e backend runs seed_demo: organizer@zoikosports.test holds the organizer lead roles of
// "Riverside Invitational" (sees the team, changes nothing); access@zoikosports.test is an owner and
// its access administrator; owner@zoikosports.test is the second owner. Roles: Doc 08 (D-058).
import { expect, test, type Browser, type Page } from '@playwright/test'
import { invitationLinkFromEmail } from '../mail'
import { manage } from '../manage'
import { DEMO_PASSWORD, openNavigation, signIn, signInAsOrganizer } from './helpers'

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

/** A Riverside Invitational member made directly in the e2e backend (as an operator would); with the demo password when they sign in. */
function makeMember(email: string, name: string, role: string, canSignIn = false) {
  manage(
    'shell',
    '-c',
    [
      'from accounts.models import User',
      'from organizations.models import Organization',
      'from organizations.services import grant_membership',
      `user = User.objects.create_user(${JSON.stringify(email)}, ${canSignIn ? JSON.stringify(DEMO_PASSWORD) : 'None'}, full_name=${JSON.stringify(name)})`,
      `grant_membership(user=user, organization=Organization.objects.get(name="Riverside Invitational"), role=${JSON.stringify(role)})`,
    ].join('; '),
  )
}

/** Another person signed in, in their own browser context. */
async function signInElsewhere(browser: Browser, email: string) {
  const context = await browser.newContext()
  const page = await context.newPage()
  await page.goto('/login')
  await signIn(page, email)
  await expect(page).toHaveURL(/\/organizer\/overview$/)
  return { page, close: () => context.close() }
}

/** The open request about one person in Pending Access & Approvals. */
const requestFor = (page: Page, text: string) => page.getByTestId('ta-request').filter({ hasText: text })

/** Answers the password step-up: a wrong password first when asked, then the right one. */
async function confirmPassword(page: Page, { wrongFirst = false } = {}) {
  const dialog = page.getByRole('dialog', { name: "Confirm It's You" })
  await expect(dialog.getByLabel('Password')).toBeFocused()
  if (wrongFirst) {
    await dialog.getByLabel('Password').fill('not-the-password')
    await dialog.getByRole('button', { name: 'Confirm' }).click()
    await expect(dialog.getByRole('alert')).toBeVisible()
  }
  await dialog.getByLabel('Password').fill(DEMO_PASSWORD)
  await dialog.getByRole('button', { name: 'Confirm' }).click()
  await expect(dialog).toBeHidden()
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

    // Live figures, access reviews included (the requests this member may decide).
    for (const figure of ['members', 'pendingInvitations', 'reviewsDue', 'groups']) {
      await expect(page.getByTestId(`ta-figure-${figure}`).locator('.org-ta-figure__value')).toHaveText(/^\d+$/)
    }

    // The seeded members of Riverside Invitational, with their roles as permission groups.
    const organizer = await findRow(page, 'Olivia Organizer')
    await expect(organizer).toContainText('Competition manager')
    await expect(organizer).toContainText('Active')
    await page.getByTestId('ta-directory').getByRole('searchbox').fill('')
    await expect(page.getByTestId('ta-group').filter({ hasText: 'Access administrator' })).toBeVisible()
    await expect(page.getByRole('heading', { name: /Pending Access & Approvals/ })).toBeVisible()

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
    await expect(drawer.getByTestId('ta-role-picker')).toHaveCount(0)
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

    // The server's roles: an owner gives any role but ownership; privileged ones need approval (D-058).
    const picker = dialog.getByTestId('ta-role-picker')
    await expect(picker.locator('label')).toHaveText([
      'Access administratorNeeds approval',
      'Competition manager',
      'Event leadNeeds approval',
      'Event participant',
      'Organization viewer',
      'Readiness reviewerNeeds approval',
      'Schedule reviewerNeeds approval',
    ])
    await expect(dialog.getByText('Choose at least one role to give them.')).toBeVisible()
    await expect(dialog.getByTestId('ta-invite-scope')).toContainText('the roles cover every competition of the organization')

    const name = unique('Ines Invitee')
    const email = `${unique('invitee')}@example.com`
    await dialog.getByLabel('Email address').fill(email)
    await dialog.getByLabel('Name (optional)').fill(name)
    await picker.getByRole('checkbox', { name: 'Competition manager' }).check()
    await picker.getByRole('checkbox', { name: 'Organization viewer' }).check()
    await dialog.getByLabel('Message (optional)').fill('Welcome to the operations team.')
    await dialog.getByRole('button', { name: 'Send Invitation' }).click()
    await expect(dialog).toBeHidden()

    // The email carries the single-use link and the note; the directory shows the invitation.
    const link = await invitationLinkFromEmail(email)
    const row = await findRow(page, name)
    await expect(row).toContainText('Competition manager, Organization viewer')
    await expect(row).toContainText('Invited')

    await row.getByRole('button', { name: `Details for ${name}` }).click()
    const drawer = page.getByTestId('ta-drawer')
    await expect(drawer).toContainText('Invitation expires')
    // Resending mails a new link; the first one stops working.
    await drawer.getByRole('button', { name: 'Resend invitation' }).click()
    await expect(drawer).toBeHidden()
    await expect(page.getByRole('status').filter({ hasText: `Invitation sent again to ${email}.` })).toBeAttached()
    await page.goto(link)
    await expect(page.getByText(/isn't valid/)).toBeVisible()
    await openTeam(page)

    await (await findRow(page, name)).getByRole('button', { name: `Details for ${name}` }).click()
    await drawer.getByRole('button', { name: 'Withdraw invitation' }).click()
    await drawer.getByRole('button', { name: 'Withdraw invitation' }).click()
    await expect(drawer).toBeHidden()
    await expect(row).toHaveCount(0)

    // The withdrawn (resent) link no longer works either.
    await page.goto(await invitationLinkFromEmail(email))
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
    const roles = drawer.getByTestId('ta-role-picker')
    await expect(roles.getByRole('checkbox', { name: 'Competition manager' })).toBeChecked()
    await roles.getByRole('checkbox', { name: 'Competition manager' }).uncheck()
    await expect(drawer.getByRole('button', { name: 'Save roles' })).toBeDisabled()
    await roles.getByRole('checkbox', { name: 'Event participant' }).check()
    await drawer.getByRole('button', { name: 'Save roles' }).click()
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
    await expect(drawer.getByTestId('ta-role-picker')).toHaveCount(0)
    await expect(drawer.getByRole('button', { name: 'Transfer ownership' })).toHaveCount(0)
  })

  test("an owner's privileged invitation asks for the password, then a second owner approves it", async ({ page, browser }) => {
    await signInAsAccessManager(page)
    await openTeam(page)
    await page.getByRole('button', { name: 'Invite Team Member' }).click()
    const dialog = page.getByRole('dialog', { name: 'Invite Team Member' })
    const email = `${unique('reviewer')}@example.com`
    await dialog.getByLabel('Email address').fill(email)
    await dialog.getByTestId('ta-role-picker').getByRole('checkbox', { name: 'Schedule reviewer' }).check()
    await dialog.getByRole('button', { name: 'Ask for Approval' }).click()
    await confirmPassword(page, { wrongFirst: true })
    await expect(dialog).toBeHidden()
    await expect(page.getByRole('status').filter({ hasText: 'Sent for approval: a second owner decides it.' })).toBeAttached()

    // Nothing is sent yet; the owner who asked can't approve their own request.
    const pending = requestFor(page, email)
    await expect(pending).toContainText('Invitation approval')
    await expect(pending).toContainText('Schedule reviewer')
    await pending.getByRole('button', { name: /^Review: Invitation approval/ }).click()
    const review = page.getByRole('dialog', { name: 'Invitation approval' })
    await expect(review.getByTestId('ta-role-notice')).toContainText('A second owner decides this request')
    await expect(review.getByRole('button', { name: 'Withdraw request' })).toBeVisible()
    await expect(review.getByRole('button', { name: 'Approve' })).toHaveCount(0)
    await review.getByRole('button', { name: 'Close' }).first().click()

    // The second owner approves it, after the password; the invitation is then emailed.
    const owner = await signInElsewhere(browser, 'owner@zoikosports.test')
    await openTeam(owner.page)
    await requestFor(owner.page, email).getByRole('button', { name: /^Review: Invitation approval/ }).click()
    const decide = owner.page.getByRole('dialog', { name: 'Invitation approval' })
    await expect(decide).toContainText('Approving asks for your password first.')
    await decide.getByRole('button', { name: 'Approve' }).click()
    await confirmPassword(owner.page)
    await expect(decide).toBeHidden()
    await expect(owner.page.getByRole('status').filter({ hasText: 'Access request approved.' })).toBeAttached()
    await expect(requestFor(owner.page, email)).toHaveCount(0)
    expect(await invitationLinkFromEmail(email)).toContain('#token=')
    const row = await findRow(owner.page, email)
    await expect(row).toContainText('Schedule reviewer')
    await expect(row).toContainText('Invited')
    await owner.close()
  })

  test('a member asks for a role and an access administrator approves it', async ({ page, browser }) => {
    const name = unique('Rhea Requester')
    const email = `${unique('requester')}@example.com`
    makeMember(email, name, 'org_viewer', true)
    const member = await signInElsewhere(browser, email)
    await openTeam(member.page)
    await member.page.getByRole('button', { name: 'Request a Role' }).click()
    const ask = member.page.getByRole('dialog', { name: 'Request Access' })
    await expect(ask.getByRole('checkbox', { name: 'Organization viewer' })).toHaveCount(0)
    await expect(ask.getByRole('checkbox', { name: 'Organization owner' })).toHaveCount(0)
    await ask.getByRole('button', { name: 'Send Request' }).click()
    await expect(ask.getByText('Choose at least one role to ask for.')).toBeVisible()
    await ask.getByRole('checkbox', { name: 'Competition manager' }).check()
    await ask.getByLabel('Why you need them (optional)').fill('I run the spring fixtures.')
    await ask.getByRole('button', { name: 'Send Request' }).click()
    await expect(ask).toBeHidden()
    // The requester sees it and could withdraw it, but not decide it.
    await requestFor(member.page, name).getByRole('button', { name: /^Review: Access request/ }).click()
    const own = member.page.getByRole('dialog', { name: 'Access request' })
    await expect(own).toContainText('I run the spring fixtures.')
    await expect(own.getByRole('button', { name: 'Withdraw request' })).toBeVisible()
    await expect(own.getByRole('button', { name: 'Approve' })).toHaveCount(0)
    await member.close()

    await signInAsAccessManager(page)
    await openTeam(page)
    await requestFor(page, name).getByRole('button', { name: /^Review: Access request/ }).click()
    const review = page.getByRole('dialog', { name: 'Access request' })
    await review.getByLabel('Note (optional)').fill('Welcome aboard.')
    await review.getByRole('button', { name: 'Approve' }).click()
    await expect(review).toBeHidden()
    await expect(requestFor(page, name)).toHaveCount(0)
    await expect(await findRow(page, name)).toContainText('Organization viewer, Competition manager')
  })

  test('an owner nominates a member as owner after the password, then withdraws the nomination', async ({ page }) => {
    const name = unique('Nora Nominee')
    makeMember(`${unique('nominee')}@example.com`, name, 'comp_manager')
    await signInAsAccessManager(page)
    await openTeam(page)
    await (await findRow(page, name)).getByRole('button', { name: `Details for ${name}` }).click()
    const drawer = page.getByTestId('ta-drawer')
    await drawer.getByRole('button', { name: 'Transfer ownership' }).click()
    await expect(drawer).toContainText(`Nominate ${name} to own the organization in your place?`)
    await drawer.getByRole('button', { name: 'Nominate as owner' }).click()
    await confirmPassword(page)
    await expect(drawer).toBeHidden()

    const pending = requestFor(page, name)
    await expect(pending).toContainText('Ownership transfer')
    await expect(pending).toContainText('Waiting for the nominee')
    await pending.getByRole('button', { name: /^Review: Ownership transfer/ }).click()
    const review = page.getByRole('dialog', { name: 'Ownership transfer' })
    await expect(review).toContainText('Owner of the organization')
    await review.getByRole('button', { name: 'Withdraw request' }).click()
    await expect(review).toBeHidden()
    await expect(requestFor(page, name)).toHaveCount(0)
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
    await page.route(/\/api\/v1\/activity\/\?kind=invitation&kind=membership&kind=access_request&kind=organization&page_size=100$/, (route) =>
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

// Notifications (backend P7, D-054, D-059 policy 2): the bell in the Organizer and Venue workspaces.
// Each test seeds its own league, venue and people, then delivers the events (the suite's
// backend runs no worker), so nothing here changes what other tests read.
import { expect, test, type Page } from '@playwright/test'
import { manage } from './manage'
import { DEMO_PASSWORD, signIn } from './organizer/helpers'

const VENUE_TILE = 'Venue (Stadium / Arena)'

/** A league director and a venue manager; the venue submits evidence, the director asks for an update. */
function seed() {
  const stamp = `${Date.now()}${Math.floor(Math.random() * 1e6)}`
  const people = { venue: `ntf-venue-${stamp}@example.com`, director: `ntf-director-${stamp}@example.com` }
  const ground = `Harbour Oval ${stamp}`
  manage(
    'shell',
    '-c',
    `
from datetime import timedelta
from django.utils import timezone
from accounts.models import User
from organizations.services import ensure_organization, grant_membership
from competitions.services import ensure_competition, schedule_event
from outbox.worker import deliver_due
from platform_core.workspace import WorkspaceContext
from readiness.services import CheckSpec, open_readiness, request_update, submit_evidence

league = ensure_organization(name="Notice League ${stamp}", kind="organizer")
ground = ensure_organization(name="${ground}", kind="venue")
def person(email, name, organization, role):
    user = User(email=email, full_name=name, is_active=True)
    user.set_password("${DEMO_PASSWORD}")
    user.save()
    grant_membership(user=user, organization=organization, role=role)
    return user
person("${people.venue}", "Lakshmi Venue", ground, ("venue_lead", "readiness_reviewer"))
director = person("${people.director}", "Arjun Director", league, ("comp_manager", "schedule_reviewer", "event_lead", "readiness_reviewer"))
cup = ensure_competition(organization=league, name="Notice Cup ${stamp}", sport="CRICKET", country="US", time_zone="America/Los_Angeles")
match = schedule_event(competition=cup, name="Notice Cup: Final", venue=ground, city="Chennai", country="IN",
                       time_zone="Asia/Kolkata", starts_at=timezone.now() + timedelta(days=5))
readiness, _ = open_readiness(event=match, checks=[CheckSpec("Stewarding plan"), CheckSpec("Fire safety certificate")])
submit_evidence(readiness.checks.get(title="Stewarding plan"), title="Stewarding plan v1")
context = WorkspaceContext(id=str(league.public_id), account_type="organization", organization_id=league.pk)
request_update(readiness, message="Private: upload the fire certificate by Friday.", actor=director, context=context)
deliver_due()
`,
  )
  return { ...people, ground }
}

/** A league with an owner, an access administrator and a member who asks for a role (D-059 policy 2). */
function seedAccessRequest() {
  const stamp = `${Date.now()}${Math.floor(Math.random() * 1e6)}`
  const people = { admin: `ntf-admin-${stamp}@example.com`, member: `Rhea Requester ${stamp}` }
  manage(
    'shell',
    '-c',
    `
from accounts.models import User
from organizations.services import ensure_organization, grant_membership, request_access
from outbox.worker import deliver_due

league = ensure_organization(name="Access League ${stamp}", kind="organizer")
def person(email, name, role):
    user = User(email=email, full_name=name, is_active=True)
    user.set_password("${DEMO_PASSWORD}")
    user.save()
    grant_membership(user=user, organization=league, role=role)
    return user
person("ntf-owner-${stamp}@example.com", "Omar Owner", "org_owner")
person("${people.admin}", "Ada Admin", "access_admin")
member = person("ntf-member-${stamp}@example.com", "${people.member}", "org_viewer")
request_access(organization=league, actor=member, roles=["comp_manager"], reason="Private: I run the spring fixtures.")
deliver_due()
`,
  )
  return people
}

async function openBell(page: Page, unread: number) {
  const bell = page.getByRole('button', { name: `Notifications, ${unread} unread` })
  await expect(bell).toBeVisible()
  await expect(page.getByTestId('notification-count')).toHaveText(String(unread))
  await bell.click()
  const panel = page.getByRole('dialog', { name: /Notifications/ })
  await expect(panel.getByTestId('notification-list')).toBeVisible()
  return panel
}

test.describe('notifications', () => {
  test('the venue confirms receipt of an update request, then opens it', async ({ page }) => {
    test.setTimeout(90_000)
    const { venue, ground } = seed()
    await page.goto('/login')
    await signIn(page, venue, VENUE_TILE)
    await expect(page.getByTestId('venue-readiness-page')).toBeVisible()

    const panel = await openBell(page, 1)
    const item = panel.getByTestId('notification')
    await expect(item).toHaveCount(1)
    await expect(item).toContainText('Update requested for Notice Cup: Final')
    await expect(item).toContainText(`asked ${ground} to update its readiness`)
    // Doc 04: the request's own message never travels in a notification.
    await expect(panel).not.toContainText('Friday')
    await expect(panel.getByRole('button', { name: 'Needs acknowledgment (1)' })).toBeVisible()

    // Reading is not acknowledging: confirm explicitly, then the receipt shows.
    await item.getByRole('button', { name: 'Confirm receipt' }).click()
    const confirm = item.getByRole('group', { name: /Confirm receipt of/ })
    await expect(confirm).toContainText('records a receipt only')
    await expect(confirm.getByRole('button', { name: 'Confirm' })).toBeFocused()
    await confirm.getByRole('button', { name: 'Confirm' }).click()
    await expect(item.getByTestId('notification-receipt')).toContainText('Receipt recorded')
    await expect(panel.getByRole('button', { name: 'Needs acknowledgment', exact: true })).toBeVisible()

    // Opening it marks it read and goes to that event's checklist.
    // Anchored: "Mark unread" names the notice too.
    await item.getByRole('button', { name: /^Update requested for Notice Cup: Final/ }).click()
    await expect(page).toHaveURL(/\/venue\/readiness\?event=[0-9a-f-]{36}/)
    await expect(page.getByRole('button', { name: 'Notifications', exact: true })).toBeVisible()
    await expect(page.getByTestId('notification-count')).toHaveCount(0)
  })

  test('the organizer hears about submitted evidence and opens the venue', async ({ page }) => {
    test.setTimeout(90_000)
    const { director, ground } = seed()
    await page.goto('/login')
    await signIn(page, director)
    await expect(page).toHaveURL(/\/organizer\/overview$/)

    const panel = await openBell(page, 1)
    const item = panel.getByTestId('notification')
    await expect(item).toContainText('Evidence submitted: Stewarding plan')
    await expect(item).toContainText(`${ground} submitted evidence for Notice Cup: Final`)
    await expect(item.getByRole('button', { name: 'Confirm receipt' })).toHaveCount(0)

    await panel.getByRole('button', { name: 'Unread', exact: true }).click()
    await expect(panel.getByTestId('notification')).toHaveCount(1)
    await panel.getByRole('button', { name: 'Mark all as read' }).click()
    await expect(panel.getByTestId('notification')).toHaveCount(0)
    await expect(panel).toContainText('No unread notifications.')

    await panel.getByRole('button', { name: 'All', exact: true }).click()
    await panel.getByTestId('notification').getByRole('button', { name: /^Evidence submitted/ }).click()
    await expect(page).toHaveURL(/\/organizer\/venues\?venue=[0-9a-f-]{36}/)
    await expect(page.getByTestId('venue-drawer').getByRole('heading', { name: ground })).toBeVisible()
  })

  test('notification settings keep required notices on and remember an optional choice', async ({ page }) => {
    test.setTimeout(90_000)
    const { director } = seed()
    await page.goto('/login')
    await signIn(page, director)
    await expect(page).toHaveURL(/\/organizer\/overview$/)

    const panel = await openBell(page, 1)
    await panel.getByRole('button', { name: 'Notification settings' }).click()
    const dialog = page.getByRole('dialog', { name: 'Notification Settings' })
    await expect(dialog).toBeVisible()
    await expect(dialog.getByTestId('notification-email-off')).toBeVisible()

    // Required notices are on and can't be switched off.
    const readiness = dialog.getByRole('group', { name: 'Readiness', exact: true })
    await expect(readiness.getByRole('checkbox', { name: /In-app/ })).toBeChecked()
    await expect(readiness.getByRole('checkbox', { name: /In-app/ })).toBeDisabled()
    await expect(readiness.getByRole('checkbox', { name: /Email/ })).toBeEnabled()
    const updates = dialog.getByRole('group', { name: 'Competition updates' })
    await expect(updates).toContainText('Email: not used')

    // An optional choice: saved, then remembered when the dialog opens again.
    await expect(dialog.getByRole('button', { name: 'Save' })).toBeDisabled()
    await updates.getByRole('checkbox', { name: /In-app/ }).uncheck()
    await dialog.getByRole('button', { name: 'Save' }).click()
    await expect(dialog.getByText('Saved. Your choices apply to new notifications.')).toBeVisible()
    await dialog.getByRole('button', { name: 'Close' }).last().click()
    await expect(dialog).toBeHidden()

    await page.getByRole('button', { name: /^Notifications/ }).click()
    await page.getByRole('dialog', { name: /Notifications/ }).getByRole('button', { name: 'Notification settings' }).click()
    const again = page.getByRole('dialog', { name: 'Notification Settings' })
    await expect(again.getByRole('group', { name: 'Competition updates' }).getByRole('checkbox', { name: /In-app/ })).not.toBeChecked()
  })

  test('an access administrator hears of a role request and opens it in Team & Access', async ({ page }) => {
    test.setTimeout(90_000)
    const { admin, member } = seedAccessRequest()
    await page.goto('/login')
    await signIn(page, admin)
    await expect(page).toHaveURL(/\/organizer\/overview$/)

    const panel = await openBell(page, 1)
    const item = panel.getByTestId('notification')
    await expect(item).toContainText(`Role request from ${member}`)
    await expect(item).toContainText('asked for Competition manager')
    // The member's reason stays in Team & Access, never in a notification (Doc 04 §07).
    await expect(panel).not.toContainText('spring fixtures')

    // Still unread, so its name starts with "Unread:" (anchored: "Mark unread" names the notice too).
    await item.getByRole('button', { name: /^Unread: Role request from/ }).click()
    await expect(page).toHaveURL(/\/organizer\/team-access\?request=[0-9a-f-]{36}/)
    const review = page.getByRole('dialog', { name: 'Access request' })
    await expect(review).toContainText(member)
    await expect(review.getByRole('button', { name: 'Approve' })).toBeVisible()
    await review.getByRole('button', { name: 'Close' }).first().click()
    await expect(review).toBeHidden()
    await expect(page).toHaveURL(/\/organizer\/team-access$/)
  })
})

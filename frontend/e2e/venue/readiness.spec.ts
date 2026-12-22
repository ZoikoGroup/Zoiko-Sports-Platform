// Venue Workspace: the venue's own readiness (backend P12.11, P12.5, D-050).
// Each test seeds its own organizer, venue and people through the backend, so submitting
// evidence changes nothing the Organizer tests read.
import { expect, test, type Page } from '@playwright/test'
import { manage } from '../manage'
import { DEMO_PASSWORD, signIn } from '../organizer/helpers'

const VENUE_TILE = 'Venue (Stadium / Arena)'

/** A league with a director, a venue with a manager, and one event whose checklist the venue works on. */
function seedVenueWithChecklist() {
  const stamp = `${Date.now()}${Math.floor(Math.random() * 1e6)}`
  const people = { venue: `venue-manager-${stamp}@example.com`, director: `venue-director-${stamp}@example.com` }
  const ground = `Deccan Ground ${stamp}`
  const script = `
from datetime import timedelta
from django.utils import timezone
from accounts.models import User
from organizations.services import ensure_organization, grant_membership
from competitions.services import ensure_competition, schedule_event
from platform_core.workspace import WorkspaceContext
from readiness.services import CheckSpec, open_readiness, request_update, review_check, submit_evidence

league = ensure_organization(name="Venue League ${stamp}", kind="organizer")
ground = ensure_organization(name="${ground}", kind="venue")
def person(email, name, organization, role):
    user = User(email=email, full_name=name, is_active=True)
    user.set_password("${DEMO_PASSWORD}")
    user.save()
    grant_membership(user=user, organization=organization, role=role)
    return user
person("${people.venue}", "Lakshmi Venue", ground, ("venue_lead", "readiness_reviewer"))
director = person("${people.director}", "Arjun Director", league, ("comp_manager", "schedule_reviewer", "event_lead", "readiness_reviewer"))
cup = ensure_competition(organization=league, name="Venue Cup ${stamp}", sport="CRICKET", country="US", time_zone="America/Los_Angeles")
match = schedule_event(competition=cup, name="Venue Cup: Match 1", venue=ground, city="Hyderabad", country="IN",
                       time_zone="Asia/Kolkata", starts_at=timezone.now() + timedelta(days=4))
readiness, _ = open_readiness(event=match, checks=[
    CheckSpec("Fire safety certificate", critical=True),
    CheckSpec("Stewarding plan"),
    CheckSpec("Internal staffing roster", shared=False),
])
steward = readiness.checks.get(title="Stewarding plan")
submit_evidence(steward, title="Stewarding plan v1")
review_check(steward, accepted=False, note="Add the north stand.")
context = WorkspaceContext(id=str(league.public_id), account_type="organization", organization_id=league.pk)
request_update(readiness, message="Please upload the fire certificate.", actor=director, context=context)
`
  manage('shell', '-c', script)
  return { ...people, ground }
}

async function signInAs(page: Page, email: string, tile?: string) {
  await page.goto('/login')
  await signIn(page, email, tile)
}

test.describe('venue readiness', () => {
  test('the venue works through its checklist and the organizer sees the shared checks', async ({ page }) => {
    test.setTimeout(150_000)
    const { venue, director, ground } = seedVenueWithChecklist()

    // The venue lands on its own page: one event, the organizer's request, every check counted.
    await signInAs(page, venue, VENUE_TILE)
    await expect(page).toHaveURL(/\/venue\/readiness$/)
    await expect(page.getByRole('heading', { level: 1, name: 'Venue Readiness' })).toBeVisible()
    await expect(page.getByTestId('venue-identity')).toContainText(ground)
    await expect(page.getByTestId('vn-stat-total')).toContainText('1')
    await expect(page.getByTestId('vn-stat-attention')).toContainText('1')
    const event = page.getByTestId('vn-event')
    await expect(event).toHaveCount(1)
    await expect(event).toContainText('Venue Cup: Match 1')
    await expect(event).toContainText('0 of 3 checks complete · 3 to do')
    await expect(page.getByTestId('vn-requests')).toContainText('“Please upload the fire certificate.”')

    // The checklist: private checks and the organizer's reason are shown to the venue.
    await event.getByRole('button', { name: 'Open checklist: Venue Cup: Match 1' }).click()
    await expect(page).toHaveURL(/\?event=/)
    const panel = page.getByTestId('vn-checklist')
    const checks = panel.getByTestId('vn-check')
    await expect(checks).toHaveCount(3)
    await expect(checks.filter({ hasText: 'Internal staffing roster' })).toContainText('Private')
    await expect(checks.filter({ hasText: 'Fire safety certificate' })).toContainText('Critical')
    await expect(checks.filter({ hasText: 'Stewarding plan' })).toContainText('Organizer: Add the north stand.')

    // Submit evidence: a description is required; then the check is Submitted.
    await panel.getByRole('button', { name: 'Submit evidence for Fire safety certificate' }).click()
    const field = panel.getByLabel('Evidence for “Fire safety certificate”')
    await expect(field).toBeFocused()
    await panel.getByRole('button', { name: 'Submit', exact: true }).click()
    await expect(panel.getByRole('alert')).toContainText('Describe the evidence')
    await field.fill('Fire NOC 2026, valid to March 2027')
    const saved = page.waitForResponse((r) => r.url().includes('/evidence/') && r.request().method() === 'POST')
    await panel.getByRole('button', { name: 'Submit', exact: true }).click()
    const response = await saved
    expect(response.status()).toBe(201)
    expect(response.request().headers()['idempotency-key']).toMatch(/^[0-9a-f-]{36}$/)
    await expect(checks.filter({ hasText: 'Fire safety certificate' })).toContainText('Submitted')

    // Send the stewarding plan again after the organizer's changes.
    await panel.getByRole('button', { name: 'Submit evidence for Stewarding plan' }).click()
    await panel.getByLabel('Evidence for “Stewarding plan”').fill('Stewarding plan v2 with the north stand')
    await panel.getByRole('button', { name: 'Submit', exact: true }).click()
    await expect(checks.filter({ hasText: 'Stewarding plan' })).toContainText('Submitted')
    await expect(checks.filter({ hasText: 'Stewarding plan' })).not.toContainText('Organizer:')
    await page.getByRole('button', { name: 'Close checklist' }).click()
    await expect(page.getByTestId('vn-stat-attention')).toContainText('0')

    // The organizer sees both shared checks waiting for review, and never the private one.
    await page.getByRole('button', { name: 'Sign out' }).click()
    // Wait for sign-out to finish: /login sends a still-signed-in person back to their workspace.
    await expect(page).toHaveURL(/\/login$/)
    await signInAs(page, director)
    await expect(page).toHaveURL(/\/organizer\/overview$/)
    await page.goto('/organizer/venues')
    await page.getByTestId('venue-row').first().getByRole('button', { name: /^Actions for / }).click()
    await page.getByRole('menuitem', { name: 'View readiness' }).click()
    const drawer = page.getByTestId('venue-drawer')
    await expect(drawer.getByTestId('venue-checks').locator('li')).toHaveCount(2)
    await expect(drawer.getByTestId('check-review')).toHaveCount(2)
    await expect(drawer).not.toContainText('Internal staffing roster')
  })

  test('an unknown checklist link opens nothing', async ({ page }) => {
    await signInAs(page, 'venue@zoikosports.test', VENUE_TILE)
    await expect(page).toHaveURL(/\/venue\/readiness$/)
    await page.goto('/venue/readiness?event=00000000-0000-4000-8000-000000000000')
    await expect(page.getByRole('heading', { level: 1, name: 'Venue Readiness' })).toBeVisible()
    await expect(page.getByTestId('vn-event').first()).toBeVisible()
    await expect(page.getByRole('dialog')).toHaveCount(0)
  })
})

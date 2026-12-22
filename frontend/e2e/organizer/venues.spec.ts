// Venues & Readiness, on live data (backend P12.1, D-047).
// The e2e backend runs seed_demo: Riverside Invitational's competition at five fictional venues
// (backend/accounts/management/demo_readiness.py):
//   Northfield Arena (pending review; 16 checks, 14 shared), Harbour Point Stadium (ready),
//   Lakeside Park (needs attention), Southern Cross Ground (pending review), Bayfront Arena (ready).
import { expect, test, type Page } from '@playwright/test'
import { invitationLinkFromEmail, linkFromEmail } from '../mail'
import { manage, organizationId } from '../manage'
import { DEMO_PASSWORD, openNavigation, signIn, signInAsOrganizer } from './helpers'

const VENUES = ['Northfield Arena', 'Lakeside Park', 'Harbour Point Stadium', 'Bayfront Arena', 'Southern Cross Ground']

async function openVenues(page: Page, query = '') {
  await signInAsOrganizer(page)
  await page.goto(`/organizer/venues${query}`)
  await expect(page.getByRole('heading', { level: 1, name: 'Venues & Readiness' })).toBeVisible()
  await expect(page.getByTestId('venue-row').first()).toBeVisible()
}

const rows = (page: Page) => page.getByTestId('venue-row')
const rowNames = (page: Page) => rows(page).locator('th .org-table__link')

test.describe('venues & readiness', () => {
  test('opens from the sidebar with live totals that match the queue', async ({ page }) => {
    await signInAsOrganizer(page)
    const nav = await openNavigation(page)
    await nav.getByRole('link', { name: 'Venues & Readiness' }).click()
    await expect(page).toHaveURL(/\/organizer\/venues$/)
    await expect(page).toHaveTitle('Venues & Readiness · Organizer · Zoiko Sports')
    await expect(page.getByTestId('venue-row').first()).toBeVisible()
    // Live: no "not connected" notice, real figures.
    await expect(page.getByTestId('not-connected')).toHaveCount(0)
    await expect(page.getByTestId('vr-stat-total')).toContainText('5')
    await expect(page.getByTestId('vr-stat-ready')).toContainText('2')
    await expect(page.getByTestId('vr-stat-pending')).toContainText('2')
    await expect(page.getByTestId('vr-stat-attention')).toContainText('1')

    // Soonest event first; every seeded venue is listed once.
    await expect(rowNames(page)).toHaveText(VENUES)
    await expect(page.getByTestId('vr-tab-all')).toHaveText('All Venues (5)')
    await expect(page.getByTestId('vr-tab-ready')).toHaveText('Ready (2)')
    const northfield = rows(page).filter({ hasText: 'Northfield Arena' })
    await expect(northfield).toContainText('Riverside Cup: Opening Round')
    await expect(northfield).toContainText('Riverside Invitational Cup')
    await expect(northfield).toContainText('Sacramento, US')
    await expect(northfield).toContainText('Pending Review')
    await expect(page.getByText(/illustrative sample data/i)).toHaveCount(0)

    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(overflow).toBe(0)
  })

  test('status tabs and the status filter filter the queue and stay in the address', async ({ page }) => {
    await openVenues(page)
    const status = page.getByRole('combobox', { name: 'Status' })

    await page.getByTestId('vr-tab-ready').click()
    await expect(page).toHaveURL(/status=ready/)
    await expect(rowNames(page)).toHaveText(['Harbour Point Stadium', 'Bayfront Arena'])
    await expect(status).toHaveValue('ready')

    await status.selectOption('needs-attention')
    await expect(page.getByTestId('vr-tab-needs-attention')).toHaveAttribute('aria-pressed', 'true')
    await expect(rowNames(page)).toHaveText(['Lakeside Park'])
    await expect(rows(page)).toContainText('Needs Attention')

    await page.getByTestId('vr-tab-all').click()
    await expect(page).not.toHaveURL(/status=/)
    await expect(rows(page)).toHaveCount(5)

    // The address keeps the filter; unknown values are ignored.
    await page.goto('/organizer/venues?status=pending-review')
    await expect(rowNames(page)).toHaveText(['Northfield Arena', 'Southern Cross Ground'])
    await page.goto('/organizer/venues?status=bogus')
    await expect(page.getByTestId('vr-tab-all')).toHaveAttribute('aria-pressed', 'true')
  })

  test('needs attention lists the problems, critical first, and opens the venue', async ({ page }) => {
    await openVenues(page)
    const card = page.locator('.org-vr-attention')
    const items = card.locator('.org-vr-attention__row')
    await expect(items).toHaveCount(2)
    await expect(items.nth(0)).toContainText('Lakeside Park')
    await expect(items.nth(0)).toContainText('Fire safety certificate: changes requested')
    await expect(items.nth(0)).toContainText('High')
    await expect(items.nth(1)).toContainText('Crowd management plan is overdue')
    await expect(items.nth(1)).toContainText('Medium')

    await items.nth(0).click()
    const drawer = page.getByTestId('venue-drawer')
    await expect(drawer.getByRole('heading', { name: 'Lakeside Park' })).toBeVisible()
    await expect(drawer.getByRole('note')).toContainText('The certificate on file expired in October')
    await page.keyboard.press('Escape')
    await expect(drawer).toBeHidden()

    await card.getByRole('button', { name: /View all/ }).click()
    await expect(page).toHaveURL(/status=needs-attention/)
    await expect(rowNames(page)).toHaveText(['Lakeside Park'])
  })

  test('the details show only the checks the venue shared', async ({ page }) => {
    await openVenues(page)
    await rows(page).getByRole('button', { name: 'Northfield Arena', exact: true }).click()
    await expect(page).toHaveURL(/venue=/)
    const drawer = page.getByTestId('venue-drawer')
    await expect(drawer.getByRole('heading', { name: 'Northfield Arena' })).toBeVisible()
    await expect(drawer.getByTestId('venue-checks').locator('li')).toHaveCount(14)
    await expect(drawer).toContainText('7 of 14')
    await expect(drawer).toContainText('Emergency evacuation plan')
    // The three checks the venue submitted offer the organizer's review (P12.10); nothing else does.
    await expect(drawer.getByTestId('check-review')).toHaveCount(3)
    await expect(drawer.getByRole('button', { name: 'Accept Emergency evacuation plan' })).toBeVisible()
    // The venue's two private checks never reach the organizer.
    await expect(drawer).not.toContainText('Internal staffing roster')
    await expect(drawer).not.toContainText('Catering supplier contracts')

    // The open drawer survives a reload (it lives in the address).
    await page.reload()
    await expect(page.getByTestId('venue-drawer').getByRole('heading', { name: 'Northfield Arena' })).toBeVisible()
  })

  test('the details panel says it is loading its checks, and retries a failed read (P12.13)', async ({ page }) => {
    await openVenues(page)
    // The queue row carries counts only; the checks come from the detail endpoint when the panel opens.
    const DETAIL = /\/api\/v1\/venue-readiness\/[0-9a-f-]{36}\/(\?.*)?$/
    let release: () => void = () => {}
    const held = new Promise<void>((resolve) => (release = resolve))
    let failNext = false
    await page.route(DETAIL, async (route) => {
      if (failNext) {
        failNext = false
        return route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ error: { code: 'unavailable', message: 'The service is busy. Try again.' } }) })
      }
      await held
      return route.continue()
    })

    await rows(page).getByRole('button', { name: 'Northfield Arena', exact: true }).click()
    const drawer = page.getByTestId('venue-drawer')
    await expect(drawer.getByRole('heading', { name: 'Northfield Arena' })).toBeVisible()
    await expect(drawer.getByTestId('venue-checks-loading')).toHaveText('Loading readiness checks…')
    await expect(drawer).toHaveAttribute('aria-busy', 'true')
    release()
    await expect(drawer.getByTestId('venue-checks-loading')).toHaveCount(0)
    await expect(drawer.getByTestId('venue-checks').locator('li')).toHaveCount(14)
    await expect(drawer).toHaveAttribute('aria-busy', 'false')

    // A failed read says why and offers a retry; the retry shows the same checks.
    await page.keyboard.press('Escape')
    failNext = true
    await rows(page).getByRole('button', { name: 'Northfield Arena', exact: true }).click()
    await expect(drawer.getByRole('alert')).toContainText('Try again')
    await drawer.getByRole('button', { name: 'Try again' }).click()
    await expect(drawer.getByTestId('venue-checks').locator('li')).toHaveCount(14)
    await expect(drawer.getByRole('alert')).toHaveCount(0)
    await page.unroute(DETAIL)
  })

  test('an organizer asks a venue for an update', async ({ page }) => {
    await openVenues(page)
    const row = rows(page).filter({ hasText: 'Southern Cross Ground' })
    await row.getByRole('button', { name: 'Actions for Southern Cross Ground' }).click()
    await page.getByRole('menuitem', { name: 'Request an update' }).click()

    const drawer = page.getByTestId('venue-drawer')
    const message = drawer.getByLabel('Message to Southern Cross Ground')
    await expect(message).toBeFocused()
    await drawer.getByRole('button', { name: 'Send request' }).click()
    await expect(drawer.getByRole('alert')).toHaveText(/Say what the venue should update/)

    await message.fill('Please submit the stewarding plan before Friday.')
    const sent = page.waitForResponse((r) => r.url().includes('/update-requests/') && r.request().method() === 'POST')
    await drawer.getByRole('button', { name: 'Send request' }).click()
    const response = await sent
    expect(response.status()).toBe(201)
    expect(response.request().headers()['idempotency-key']).toMatch(/^[0-9a-f-]{36}$/)
    await expect(drawer.getByRole('status')).toHaveText(/Request sent/)
    await expect(message).toHaveValue('')
  })

  test('the regional snapshot shows the design’s four region groups', async ({ page }) => {
    await openVenues(page)
    // North America: Northfield + Lakeside; Europe: Harbour Point; Asia-Pacific: Bayfront (Asia) + Southern Cross (Oceania).
    const groups = [
      ['north-america', 'North America', '0 / 2 Ready', '0%'],
      ['europe', 'Europe', '1 / 1 Ready', '100%'],
      ['asia-pacific', 'Asia-Pacific', '1 / 2 Ready', '50%'],
      ['rest-of-world', 'Rest of World', 'No venues', '—'],
    ]
    for (const [key, label, figures, share] of groups) {
      const group = page.getByTestId(`vr-region-${key}`)
      await expect(group).toContainText(label)
      await expect(group).toContainText(figures)
      await expect(group.locator('.org-vr-region__pct')).toHaveText(share)
    }
    await expect(page.locator('.org-vr-region')).toHaveText([/^North America/, /^Europe/, /^Asia-Pacific/, /^Rest of World/])
    await expect(page.getByRole('progressbar', { name: 'Europe ready' })).toHaveAttribute('aria-valuenow', '100')

    const competition = page.getByRole('combobox', { name: 'Competition', exact: true })
    await expect(competition.locator('option')).toHaveText(['All Competitions', 'Riverside Invitational Cup'])
    // Several venues have something today in their own time zone (seeded relative to now).
    await expect(page.locator('.org-vr-activity .org-list__row').first()).toBeVisible()
  })

  test('the region and competition filters scope the cards, tab counts and side cards', async ({ page }) => {
    await openVenues(page)
    const status = page.getByTestId('vr-status')
    await expect(status).toContainText('Showing all venues')

    await page.getByRole('combobox', { name: 'Region' }).selectOption('europe')
    await expect(rowNames(page)).toHaveText(['Harbour Point Stadium'])
    await expect(page.getByTestId('vr-tab-all')).toHaveText('All Venues (1)')
    await expect(page.getByTestId('vr-tab-ready')).toHaveText('Ready (1)')
    await expect(page.getByTestId('vr-tab-needs-attention')).toHaveText('Needs Attention (0)')
    await expect(page.getByTestId('vr-stat-total')).toContainText('1')
    await expect(page.getByTestId('vr-stat-attention')).toContainText('0')
    // Lakeside Park (North America) is out of scope: nothing needs attention in Europe.
    await expect(page.locator('.org-vr-attention')).toContainText('No venue needs your attention.')
    await expect(page.locator('.org-vr-activity')).not.toContainText('Northfield Arena')
    // The snapshot still compares every region.
    await expect(page.getByTestId('vr-region-north-america')).toContainText('0 / 2 Ready')
    await expect(status).toContainText('Showing Europe')

    await status.getByRole('button', { name: 'Show all' }).click()
    await expect(page.getByRole('combobox', { name: 'Region' })).toHaveValue('all')
    await expect(page.getByTestId('vr-tab-all')).toHaveText('All Venues (5)')
    await expect(page.locator('.org-vr-attention__row')).toHaveCount(2)

    // A competition with no venues empties every figure (none is invented).
    await page.goto('/organizer/venues?competition=cmp-anything')
    await expect(page.getByTestId('vr-tab-all')).toHaveText('All Venues (0)')
    await expect(page.getByTestId('vr-stat-total')).toContainText('0')
    await expect(page.getByText('No regional readiness to show yet.')).toBeVisible()
    await expect(status).toContainText('Showing Selected competition')
  })

  test('“View all venues” is always offered and clears the status and competition filters', async ({ page }) => {
    await openVenues(page)
    const viewAll = page.getByTestId('vr-view-all')
    // Five venues, no filter: everything is already shown.
    await expect(viewAll).toBeVisible()
    await expect(viewAll).toBeDisabled()

    await page.getByTestId('vr-tab-ready').click()
    await expect(rows(page)).toHaveCount(2)
    await expect(viewAll).toBeEnabled()
    await viewAll.click()
    await expect(page).not.toHaveURL(/status=/)
    await expect(rows(page)).toHaveCount(5)
    await expect(viewAll).toBeDisabled()
  })

  test('each venue keeps one tile colour, in the table and in its details', async ({ page }) => {
    await openVenues(page)
    const tile = rows(page).filter({ hasText: 'Lakeside Park' }).locator('.org-vr-tile')
    const tone = (await tile.getAttribute('class'))?.match(/org-vr-tile--(\w+)/)?.[1]
    expect(['blue', 'violet', 'green', 'orange']).toContain(tone)
    await rows(page).getByRole('button', { name: 'Lakeside Park', exact: true }).click()
    await expect(page.getByTestId('venue-drawer').locator('.org-vr-tile')).toHaveClass(new RegExp(`org-vr-tile--${tone}`))
  })

  test('hero actions lead to the review queue and the calendar', async ({ page }) => {
    await openVenues(page)
    await page.getByRole('button', { name: 'Review Readiness' }).click()
    await expect(page).toHaveURL(/status=pending-review/)
    await expect(page.getByRole('heading', { name: 'Venue Readiness Queue' })).toBeFocused()

    await page.getByRole('link', { name: 'Venue Calendar' }).click()
    await expect(page).toHaveURL(/\/organizer\/fixtures$/)
    await expect(page.getByRole('heading', { level: 1, name: 'Fixtures & Schedule' })).toBeVisible()
  })

  test('links from other pages arrive filtered and open nothing unknown', async ({ page }) => {
    await openVenues(page)
    await page.goto('/organizer/venues?competition=cmp-anything&venue=vr-anything')
    const competition = page.getByRole('combobox', { name: 'Competition', exact: true })
    await expect(competition).toHaveValue('cmp-anything')
    await expect(page.getByText('No venues match these filters.')).toBeVisible()
    await expect(page.getByRole('dialog')).toHaveCount(0)

    await competition.selectOption('all')
    await expect(page).not.toHaveURL(/competition=/)
    await expect(rows(page)).toHaveCount(5)
  })
})

test.describe('venues & readiness: a real organizer with no venue readiness', () => {
  test('every section shows its empty state and no figure is invented', async ({ page }) => {
    // Creating a real organizer and account (three backend commands, two emails) takes longer
    // than one page test on a cold machine.
    test.setTimeout(180_000)
    // A real organizer created through the backend (no intercepted or fabricated responses),
    // with a competition director who has no competitions, events or venues yet.
    const stamp = `${Date.now()}-${Math.floor(Math.random() * 1e6)}`
    const league = `Empty League ${stamp}`
    const email = `empty-director-${stamp}@example.com`
    const password = 'Fresh-Pitch-2026!'
    manage('organizations', 'create', '--name', league, '--kind', 'organizer', '--verified')

    await page.goto('/register')
    await page.getByLabel('Full name').fill('Emma Empty')
    await page.getByLabel('Email address').fill(email)
    await page.getByLabel('Password', { exact: true }).fill(password)
    await page.getByRole('button', { name: 'Create account' }).click()
    await page.goto(await linkFromEmail(email, '/verify-email'))
    await expect(page.getByRole('heading', { name: 'Email verified' })).toBeVisible()

    manage('organizations', 'invite', organizationId(league), '--email', email, '--role', 'comp_manager')
    await page.goto(await invitationLinkFromEmail(email))
    await page.getByRole('button', { name: 'Sign in to accept' }).click()
    await page.getByRole('radio', { name: 'Individual (Participant / Staff)' }).check()
    await page.getByLabel('Email address').fill(email)
    await page.getByLabel('Password', { exact: true }).fill(password)
    await page.getByRole('button', { name: 'Sign In', exact: true }).click()
    await page.getByRole('button', { name: 'Accept invitation' }).click()
    await expect(page).not.toHaveURL(/\/invitations\/accept$/)

    await page.goto('/organizer/venues')
    await expect(page.getByRole('heading', { level: 1, name: 'Venues & Readiness' })).toBeVisible()
    // Live data, genuinely empty: not the "not connected" notice, and zeros rather than invented figures.
    await expect(page.getByTestId('not-connected')).toHaveCount(0)
    await expect(page.getByTestId('vr-updated')).toHaveText(/^Updated /)
    for (const key of ['total', 'ready', 'pending', 'attention']) {
      await expect(page.getByTestId(`vr-stat-${key}`)).toContainText('0')
    }
    await expect(page.getByTestId('vr-tab-all')).toHaveText('All Venues (0)')
    await expect(page.getByTestId('venue-row')).toHaveCount(0)
    await expect(page.getByText('No venues share readiness with your events yet.')).toBeVisible()
    await expect(page.locator('.org-vr-attention')).toContainText('No venue needs your attention.')
    await expect(page.locator('.org-vr-activity')).toContainText('No venue activity today.')
    await expect(page.locator('.org-vr-regions')).toContainText('No regional readiness to show yet.')
    await expect(page.getByTestId('vr-view-all')).toBeDisabled()
    // The seeded demo venues belong to another organizer and never appear here.
    for (const venue of VENUES) await expect(page.getByText(venue)).toHaveCount(0)
  })
})

/**
 * A real organizer (its own league, director and venue) with one event in three days whose two
 * shared checks the venue has submitted, set up through the backend's services: the venue
 * workspace does not exist yet. Its own data, so reviewing it changes nothing other tests read.
 */
function seedOrganizerAwaitingReview() {
  const stamp = `${Date.now()}${Math.floor(Math.random() * 1e6)}`
  const email = `review-director-${stamp}@example.com`
  const venue = `Review Ground ${stamp}`
  const script = `
from datetime import timedelta
from django.utils import timezone
from accounts.models import User
from organizations.services import ensure_organization, grant_membership
from competitions.services import ensure_competition, schedule_event
from readiness.services import CheckSpec, open_readiness, submit_evidence

league = ensure_organization(name="Review League ${stamp}", kind="organizer")
ground = ensure_organization(name="${venue}", kind="venue")
user = User(email="${email}", full_name="Rory Review", is_active=True)
user.set_password("${DEMO_PASSWORD}")
user.save()
grant_membership(user=user, organization=league, role=("comp_manager", "schedule_reviewer", "event_lead", "readiness_reviewer"))
cup = ensure_competition(organization=league, name="Review Cup ${stamp}", sport="SOCCER", country="US", time_zone="America/Los_Angeles")
final = schedule_event(competition=cup, name="Review Cup: Final", venue=ground, city="Leeds", country="GB",
                       time_zone="Europe/London", starts_at=timezone.now() + timedelta(days=3))
readiness, _ = open_readiness(event=final, checks=[CheckSpec("Fire safety certificate"), CheckSpec("Stewarding plan")])
for check in readiness.checks.order_by("position"):
    submit_evidence(check, title=f"{check.title}: evidence pack")
`
  manage('shell', '-c', script)
  return { email, venue }
}

test.describe('venues & readiness: the organizer reviews submitted checks (P12.10)', () => {
  test('Event-Day leads to the review; accept one check and send the other back with a reason', async ({ page }) => {
    test.setTimeout(120_000)
    const { email, venue } = seedOrganizerAwaitingReview()
    await page.goto('/login')
    await signIn(page, email)
    await expect(page).toHaveURL(/\/organizer\/overview$/)

    // Event-Day's "Needs Your Decision" lists both submitted checks; "Review" opens the first one.
    await page.goto('/organizer/event-day')
    const decisions = page.getByTestId('ed-decisions')
    await expect(decisions.getByTestId('ed-decision')).toHaveCount(2)
    await decisions.getByRole('link', { name: 'Review: Fire safety certificate' }).click()
    await expect(page).toHaveURL(/\/organizer\/venues\?venue=[^&]+&review=/)
    const drawer = page.getByTestId('venue-drawer')
    await expect(drawer.getByRole('heading', { name: venue })).toBeVisible()
    await expect(drawer.getByTestId('check-review')).toHaveCount(2)
    const accept = drawer.getByRole('button', { name: 'Accept Fire safety certificate' })
    await expect(accept).toBeFocused()

    // Accept: saved with a fresh Idempotency-Key, and the check shows as accepted after the refresh.
    const accepted = page.waitForResponse((r) => r.url().includes('/review/') && r.request().method() === 'POST')
    await accept.click()
    const response = await accepted
    expect(response.status()).toBe(200)
    expect(response.request().headers()['idempotency-key']).toMatch(/^[0-9a-f-]{36}$/)
    expect(response.request().postDataJSON()).toEqual({ accepted: true, note: '' })
    const checks = drawer.getByTestId('venue-checks').locator('li')
    await expect(checks.filter({ hasText: 'Fire safety certificate' })).toContainText('Accepted')
    await expect(drawer.getByTestId('check-review')).toHaveCount(1)

    // Send back: a reason is required, then the venue needs attention with that reason.
    await drawer.getByRole('button', { name: 'Request changes to Stewarding plan' }).click()
    const note = drawer.getByLabel('What should the venue change in “Stewarding plan”?')
    await expect(note).toBeFocused()
    await drawer.getByRole('button', { name: 'Send back' }).click()
    await expect(drawer.getByTestId('check-review').getByRole('alert')).toHaveText(/Say what the venue should change/)
    await note.fill('The plan has no steward count for the north stand.')
    await drawer.getByRole('button', { name: 'Send back' }).click()
    await expect(checks.filter({ hasText: 'Stewarding plan' })).toContainText('Changes requested')
    await expect(drawer.getByTestId('check-review')).toHaveCount(0)
    await expect(drawer).toContainText('Stewarding plan: changes requested (The plan has no steward count for the north stand.)')

    await page.getByRole('button', { name: 'Close details' }).click()
    await expect(rows(page)).toHaveCount(1)
    await expect(rows(page).first()).toContainText('Needs Attention')
    await expect(page.locator('.org-vr-attention')).toContainText('Stewarding plan: changes requested')
    await expect(page.getByTestId('vr-stat-attention')).toContainText('1')
  })
})

/** A real organizer (its own league, director and venue) with one event in five days and no checklist yet. */
function seedOrganizerWithoutChecklist() {
  const stamp = `${Date.now()}${Math.floor(Math.random() * 1e6)}`
  const email = `setup-director-${stamp}@example.com`
  const venue = `Setup Ground ${stamp}`
  const script = `
from datetime import timedelta
from django.utils import timezone
from accounts.models import User
from organizations.services import ensure_organization, grant_membership
from competitions.services import ensure_competition, schedule_event

league = ensure_organization(name="Setup League ${stamp}", kind="organizer")
ground = ensure_organization(name="${venue}", kind="venue")
user = User(email="${email}", full_name="Sam Setup", is_active=True)
user.set_password("${DEMO_PASSWORD}")
user.save()
grant_membership(user=user, organization=league, role=("comp_manager", "schedule_reviewer", "event_lead", "readiness_reviewer"))
cup = ensure_competition(organization=league, name="Setup Cup ${stamp}", sport="CRICKET", country="US", time_zone="America/Los_Angeles")
schedule_event(competition=cup, name="Setup Cup: Match 1", venue=ground, city="Hyderabad", country="IN",
                       time_zone="Asia/Kolkata", starts_at=timezone.now() + timedelta(days=5))
`
  manage('shell', '-c', script)
  return { email, venue }
}

test.describe('venues & readiness: the organizer sets up a venue checklist (P12.12)', () => {
  test('from the empty queue: keep the suggested checks, untick one, add one, and the venue appears', async ({ page }) => {
    test.setTimeout(120_000)
    const { email, venue } = seedOrganizerWithoutChecklist()
    await page.goto('/login')
    await signIn(page, email)
    await expect(page).toHaveURL(/\/organizer\/overview$/)

    await page.goto('/organizer/venues')
    const empty = page.getByTestId('vr-queue-empty')
    await expect(empty).toContainText('No venues share readiness with your events yet.')
    await empty.getByRole('button', { name: 'Set Up Readiness' }).click()
    await expect(page).toHaveURL(/new=readiness/)

    const dialog = page.getByRole('dialog', { name: 'Set Up Readiness' })
    const event = dialog.getByLabel('Event')
    await expect(event).toBeFocused()
    await expect(event.locator('option:checked')).toHaveText(new RegExp(`^Setup Cup: Match 1 — ${venue}`))
    await expect(dialog.getByTestId('setup-event')).toContainText('Hyderabad')
    await expect(dialog.getByTestId('setup-event')).toContainText('IST')
    const checks = dialog.getByTestId('setup-checks').locator('li')
    await expect(checks).toHaveCount(12)
    await expect(dialog.getByLabel('Stadium safety certificate is safety-critical')).toBeChecked()
    await expect(dialog.getByText('(12 selected)')).toBeVisible()

    // Untick one, add one of its own (critical), and refuse a duplicate.
    await checks.filter({ hasText: 'Spectator signage' }).getByRole('checkbox').first().uncheck()
    await dialog.getByLabel('Add a check').fill('Police permission letter')
    await dialog.locator('.org-vr-setup__add').getByRole('checkbox').check()
    await dialog.getByRole('button', { name: 'Add', exact: true }).click()
    await dialog.getByLabel('Add a check').fill('floodlight TEST')
    await dialog.getByLabel('Add a check').press('Enter')
    await expect(dialog).toContainText('“floodlight TEST” is already on the list.')
    await dialog.getByLabel('Add a check').fill('')
    await expect(dialog.getByText('(12 selected)')).toBeVisible()

    const saved = page.waitForResponse((r) => r.url().endsWith('/api/v1/venue-readiness/') && r.request().method() === 'POST')
    await dialog.getByRole('button', { name: 'Set Up Checklist' }).click()
    const response = await saved
    expect(response.status()).toBe(201)
    expect(response.request().headers()['idempotency-key']).toMatch(/^[0-9a-f-]{36}$/)
    const body = response.request().postDataJSON()
    expect(body.checks).toHaveLength(12)
    expect(body.checks).toContainEqual({ title: 'Police permission letter', critical: true })
    expect(body.checks).not.toContainEqual(expect.objectContaining({ title: 'Spectator signage' }))
    expect(body.due_at).toBeNull()

    // The details open on the new checklist, and the venue joins the queue.
    const drawer = page.getByTestId('venue-drawer')
    await expect(drawer.getByRole('heading', { name: venue })).toBeVisible()
    await expect(drawer.getByTestId('venue-checks').locator('li')).toHaveCount(12)
    await expect(drawer.getByTestId('venue-checks')).toContainText('Police permission letter')
    await page.getByRole('button', { name: 'Close details' }).click()
    await expect(rows(page)).toHaveCount(1)
    await expect(rows(page).first()).toContainText(venue)
    await expect(page.getByTestId('vr-stat-total')).toContainText('1')

    // Nothing else needs a checklist now: the form says so and offers to create an event.
    await page.getByRole('button', { name: 'Set Up Readiness' }).click()
    await expect(dialog.getByTestId('setup-nothing')).toContainText('Every upcoming event')
    await expect(dialog.getByRole('link', { name: 'Create Event' })).toHaveAttribute('href', '/organizer/competitions?new=event')
  })
})

const SCREEN = '**/api/v1/organizer/venues/'
const serverError = { status: 500, contentType: 'application/json', body: JSON.stringify({ error: { code: 'server_error', message: 'Something went wrong on our side. Please try again.' } }) }

test.describe('venues & readiness: freshness, failures, themes, permissions', () => {
  test('the data refreshes every minute and on demand, and says when it was updated', async ({ page }) => {
    await page.clock.install()
    await openVenues(page)
    await expect(page.getByTestId('vr-updated')).toHaveText(/^Updated \d{1,2}:\d{2} [AP]M$/)

    // Automatic: one minute later the page fetches again on its own.
    const automatic = page.waitForRequest((r) => r.url().endsWith('/api/v1/organizer/venues/'))
    await page.clock.fastForward(61_000)
    await automatic

    // Manual: the refresh button fetches at once and keeps the page on screen.
    const manual = page.waitForRequest((r) => r.url().endsWith('/api/v1/organizer/venues/'))
    await page.getByRole('button', { name: 'Refresh venue readiness' }).click()
    await manual
    await expect(page.getByTestId('vr-updated')).toHaveText(/^Updated /)
    await expect(rows(page)).toHaveCount(5)
  })

  test('a failed refresh keeps the data and says so; a failed first load shows the error state', async ({ page }) => {
    await openVenues(page)
    await page.route(SCREEN, (route) => route.fulfill(serverError))
    await page.getByRole('button', { name: 'Refresh venue readiness' }).click()
    await expect(page.getByTestId('vr-updated')).toHaveText(/^Couldn't refresh\. Showing data from /)
    await expect(rows(page)).toHaveCount(5)

    await page.reload()
    await expect(page.getByRole('alert')).toContainText("We couldn't load venue readiness")
    await page.unroute(SCREEN)
    await page.getByRole('button', { name: 'Try again' }).click()
    await expect(rows(page)).toHaveCount(5)
  })

  test('the page renders in the dark theme', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('zs.theme', 'dark'))
    await openVenues(page)
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    const channels = (css: string) => (css.match(/\d+(\.\d+)?/g) ?? []).slice(0, 4).map(Number)
    const card = await page.locator('.org-vr-queue').evaluate((el) => getComputedStyle(el).backgroundColor)
    const title = await page.getByRole('heading', { name: 'Venue Readiness Queue' }).evaluate((el) => getComputedStyle(el).color)
    const [r, g, b, alpha = 1] = channels(card)
    // An opaque dark card under light text.
    expect(alpha).toBeGreaterThan(0.5)
    expect(Math.max(r, g, b)).toBeLessThan(80)
    expect(Math.min(...channels(title).slice(0, 3))).toBeGreaterThan(180)
  })

  test('at laptop width the side cards sit below the queue and the table fits', async ({ page }, info) => {
    test.skip(info.project.name !== 'desktop', 'one laptop viewport is enough')
    await page.setViewportSize({ width: 1366, height: 768 })
    await openVenues(page)
    const queue = await page.locator('.org-vr-queue').boundingBox()
    const attention = await page.locator('.org-vr-attention').boundingBox()
    expect(attention!.y).toBeGreaterThan(queue!.y + queue!.height)
    const overflow = await page.locator('.org-vr-queue__scroll').evaluate((el) => el.scrollWidth - el.clientWidth)
    expect(overflow).toBe(0)
  })

  test('a role without the permissions is not offered “Request an update”, the review or the set-up', async ({ page }) => {
    await signInAsOrganizer(page)
    // The session the server returns for a role whose permissions lack readiness.request_update, .review and .setup.
    await page.route('**/api/v1/auth/session/', async (route) => {
      const response = await route.fetch()
      const session = await response.json()
      session.permissions = (session.permissions ?? []).filter((p: string) => !['readiness.request_update', 'readiness.review', 'readiness.setup'].includes(p))
      await route.fulfill({ response, json: session })
    })
    await page.goto('/organizer/venues?new=readiness')
    await expect(rows(page).first()).toBeVisible()
    await expect(page.getByRole('button', { name: 'Set Up Readiness' })).toHaveCount(0)
    await expect(page.getByRole('dialog', { name: 'Set Up Readiness' })).toHaveCount(0)
    await rows(page).first().getByRole('button', { name: /^Actions for / }).click()
    await expect(page.getByRole('menuitem', { name: 'View readiness' })).toBeVisible()
    await expect(page.getByRole('menuitem', { name: 'Request an update' })).toHaveCount(0)
    await page.getByRole('menuitem', { name: 'View readiness' }).click()
    await expect(page.getByTestId('venue-drawer')).toBeVisible()
    await expect(page.getByTestId('venue-drawer').getByRole('button', { name: 'Send request' })).toHaveCount(0)
    await expect(page.getByTestId('venue-drawer').getByTestId('check-review')).toHaveCount(0)
  })
})

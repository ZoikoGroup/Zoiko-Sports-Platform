// Event-Day Coordination. Events are live from GET /api/v1/events/ (backend P5.8), each with its
// venue readiness when the venue has a checklist (backend P12.1, GET /api/v1/organizer/venues/);
// coordination sessions, run of show and exceptions
// are not built yet (backend P12.2), so those parts show their "not connected" state.
//
// The demo seed's events are 6–20 days ahead (backend/accounts/management/demo_readiness.py), so
// for Riverside nothing is "today". A second, real organizer with events today is created through
// the backend's own services (no intercepted or invented responses) for the today-specific tests.
import { expect, test, type Page } from '@playwright/test'
import { manage } from '../manage'
import { DEMO_PASSWORD, openNavigation, signIn, signInAsOrganizer } from './helpers'

const NEXT_EVENT = 'Riverside Cup: Opening Round' // Northfield Arena, in 6 days
const NORTHFIELD_SUBMITTED = ['Emergency evacuation plan', 'Stewarding plan', 'Broadcast and media positions']

async function openEventDay(page: Page, query = '') {
  await page.goto(`/organizer/event-day${query}`)
  await expect(page.getByRole('heading', { level: 1, name: 'Event-Day Coordination' })).toBeVisible()
  await expect(page.getByTestId('ed-event')).toBeVisible()
}

/** A figure the server cannot provide yet reads "—" and "Not available", never a number. */
async function expectUnknown(page: Page, testId: string) {
  const card = page.getByTestId(testId)
  await expect(card).toContainText('—')
  await expect(card).toContainText('Not available')
  await expect(card.locator('strong')).not.toContainText(/\d/)
}

/**
 * A real organizer with two events today and one in two days, set up through the backend's
 * services (organizations, competitions, readiness), in a time zone where it is daytime now so
 * that "an hour ago" and "in three hours" are both today at the venue.
 */
function seedOrganizerWithEventsToday() {
  const stamp = `${Date.now()}${Math.floor(Math.random() * 1e6)}`
  const email = `day-director-${stamp}@example.com`
  const script = `
from datetime import timedelta
from zoneinfo import ZoneInfo
from django.utils import timezone
from accounts.models import User
from organizations.services import ensure_organization, grant_membership
from competitions.services import ensure_competition, schedule_event
from readiness.services import CheckSpec, open_readiness, submit_evidence, review_check

now = timezone.now()
zones = ["Pacific/Kiritimati", "Pacific/Auckland", "Australia/Sydney", "Asia/Tokyo", "Asia/Kolkata", "Asia/Dubai",
         "Europe/Berlin", "Europe/London", "Atlantic/Azores", "America/Sao_Paulo", "America/New_York",
         "America/Chicago", "America/Denver", "America/Los_Angeles", "America/Anchorage", "Pacific/Honolulu",
         "Pacific/Pago_Pago"]
zone = next(z for z in zones if 7 <= now.astimezone(ZoneInfo(z)).hour <= 19)
league = ensure_organization(name="Day League ${stamp}", kind="organizer")
arena = ensure_organization(name="Day Arena ${stamp}", kind="venue")
user = User(email="${email}", full_name="Dana Day", is_active=True)
user.set_password("${DEMO_PASSWORD}")
user.save()
grant_membership(user=user, organization=league, role=("comp_manager", "schedule_reviewer", "event_lead", "readiness_reviewer"))
cup = ensure_competition(organization=league, name="Day Cup ${stamp}", sport="SOCCER", country="US", time_zone="America/Los_Angeles")
place = dict(venue=arena, city="Riverbend", country="US", time_zone=zone)
morning = schedule_event(competition=cup, name="Day Cup: Morning Match", starts_at=now - timedelta(hours=1), **place)
evening = schedule_event(competition=cup, name="Day Cup: Evening Match", starts_at=now + timedelta(hours=3), **place)
final = schedule_event(competition=cup, name="Day Cup: Final", starts_at=now + timedelta(days=2), **place)

done, _ = open_readiness(event=morning, checks=[CheckSpec("Pitch inspection")])
pitch = done.checks.get()
submit_evidence(pitch, title="Pitch report")
review_check(pitch, accepted=True)

open_, _ = open_readiness(event=evening, checks=[
    CheckSpec("Gate access and entry checks"),
    CheckSpec("Stewarding briefing", critical=True, due_at=now - timedelta(minutes=30)),
    CheckSpec("Floodlight test"),
])
gate, stewards, lights = open_.checks.order_by("position")
submit_evidence(gate, title="Gate inspection report")
submit_evidence(lights, title="Floodlight report")
review_check(lights, accepted=True)
open_readiness(event=final, checks=[CheckSpec("Stadium safety certificate")])
print(zone)
`
  const zone = manage('shell', '-c', script).trim().split(/\r?\n/).pop()
  return { email, zone }
}

/** A real organizer with one event today whose venue has no readiness checklist. */
function seedOrganizerWithEventWithoutChecklist() {
  const stamp = `${Date.now()}${Math.floor(Math.random() * 1e6)}`
  const email = `bare-director-${stamp}@example.com`
  const script = `
from datetime import timedelta
from zoneinfo import ZoneInfo
from django.utils import timezone
from accounts.models import User
from organizations.services import ensure_organization, grant_membership
from competitions.services import ensure_competition, schedule_event

now = timezone.now()
zones = ["Pacific/Kiritimati", "Pacific/Auckland", "Australia/Sydney", "Asia/Tokyo", "Asia/Kolkata", "Asia/Dubai",
         "Europe/Berlin", "Europe/London", "Atlantic/Azores", "America/Sao_Paulo", "America/New_York",
         "America/Chicago", "America/Denver", "America/Los_Angeles", "America/Anchorage", "Pacific/Honolulu",
         "Pacific/Pago_Pago"]
zone = next(z for z in zones if 7 <= now.astimezone(ZoneInfo(z)).hour <= 19)
league = ensure_organization(name="Bare League ${stamp}", kind="organizer")
arena = ensure_organization(name="Bare Arena ${stamp}", kind="venue")
user = User(email="${email}", full_name="Bea Bare", is_active=True)
user.set_password("${DEMO_PASSWORD}")
user.save()
grant_membership(user=user, organization=league, role=("comp_manager", "schedule_reviewer", "event_lead", "readiness_reviewer"))
cup = ensure_competition(organization=league, name="Bare Cup ${stamp}", sport="SOCCER", country="US", time_zone="America/Los_Angeles")
schedule_event(competition=cup, name="Bare Cup: Friendly", venue=arena, city="Riverbend", country="US",
               time_zone=zone, starts_at=now + timedelta(hours=2))
`
  manage('shell', '-c', script)
  return { email }
}

test.describe('event-day coordination (demo organizer: no events today)', () => {
  test('opens from the sidebar with live events and readiness, and says what is not connected', async ({ page }) => {
    await signInAsOrganizer(page)
    const nav = await openNavigation(page)
    await nav.getByRole('link', { name: 'Event-Day Coordination' }).click()
    await expect(page).toHaveURL(/\/organizer\/event-day$/)
    await expect(page).toHaveTitle('Event-Day Coordination · Organizer · Zoiko Sports')
    await expect(page.getByRole('heading', { level: 1, name: 'Event-Day Coordination' })).toBeVisible()

    // Live page (not the "not connected" notice), with the part that is not built yet named.
    await expect(page.getByTestId('not-connected')).toHaveCount(0)
    await expect(page.getByTestId('ed-partial')).toContainText('Events, venues and readiness are live.')
    await expect(page.getByTestId('ed-updated')).toHaveText(/^Updated /)

    // Nothing is today for Riverside: real zeros, and unknown figures for what needs event-day coordination.
    await expect(page.getByTestId('ed-stat-today')).toContainText('0')
    await expect(page.getByTestId('ed-stat-action')).toContainText('0')
    await expect(page.getByTestId('ed-stat-action')).toContainText('Venue readiness only')
    for (const id of ['ed-stat-on-schedule', 'ed-stat-incidents', 'ed-stat-live']) await expectUnknown(page, id)
    await expect(page.getByTestId('ed-events')).toContainText('No events today.')
    await expect(page.getByTestId('ed-event-row')).toHaveCount(0)

    // The next event is the one coordinated by default.
    await expect(page.getByTestId('ed-event')).toContainText(NEXT_EVENT)
    await expect(page.getByTestId('ed-event')).toContainText('Northfield Arena · Sacramento, US')
    await expect(page.getByTestId('ed-event-day')).toContainText('In 6 days')
    await expect(page.getByTestId('ed-venue-time')).toContainText(/Venue-local time: \d{1,2}:\d{2} [AP]M \(UTC−[78]\)/)
    await expect(page.getByTestId('ed-next')).toContainText(NEXT_EVENT)
    await expect(page.getByTestId('ed-next')).toContainText('In 6 days')

    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(overflow).toBe(0)
  })

  test("the selected event's decisions and checklist come from its venue readiness", async ({ page }) => {
    await signInAsOrganizer(page)
    await openEventDay(page)

    // Northfield: three checks submitted by the venue await the organizer's review.
    const decisions = page.getByTestId('ed-decision')
    await expect(decisions).toHaveCount(3)
    await expect(page.getByTestId('ed-decisions-count')).toHaveText('3')
    for (const title of NORTHFIELD_SUBMITTED) await expect(page.getByTestId('ed-decisions')).toContainText(title)
    await expect(page.getByTestId('ed-decisions')).toContainText('Decisions on event-day exceptions appear when event-day coordination is connected.')

    // Venue readiness: 7 of the 14 shared checks accepted; the other sections are not connected.
    await expect(page.getByTestId('ed-check-venue')).toContainText('7 / 14')
    await expect(page.getByTestId('ed-checklist')).toContainText('50% of venue checks accepted')
    for (const key of ['staffing', 'safety', 'broadcast', 'post-event']) {
      await expect(page.getByTestId(`ed-check-${key}`)).toContainText('Not available')
    }

    // Run of show: the real scheduled start, and the milestones that need event-day coordination.
    await expect(page.getByTestId('ed-ros-start')).toContainText('7:00 PM')
    await expect(page.getByTestId('ed-ros-pending')).toBeVisible()

    // "Review" opens that venue's readiness details on Venues & Readiness.
    await decisions.filter({ hasText: 'Stewarding plan' }).getByRole('link', { name: /^Review: / }).click()
    await expect(page).toHaveURL(/\/organizer\/venues\?venue=/)
    await expect(page.getByTestId('venue-drawer')).toBeVisible()
    await expect(page.getByTestId('venue-drawer')).toContainText('Northfield Arena')
  })

  test('changing the selected event follows the address, and problems offer a follow-up', async ({ page }) => {
    await signInAsOrganizer(page)
    await openEventDay(page)
    await page.getByRole('combobox', { name: 'Change selected event' }).selectOption({ label: 'Riverside Cup: Quarter-final · In 9 days' })
    await expect(page).toHaveURL(/event=/)
    await expect(page.getByTestId('ed-event')).toContainText('Lakeside Park')

    const followUp = page.getByTestId('ed-decision').filter({ hasText: 'Fire safety certificate: changes requested' })
    await expect(followUp).toBeVisible()
    await expect(followUp.getByRole('link', { name: /^Follow up: / })).toHaveAttribute('href', /request=1/)

    // The address keeps the choice; an unknown event falls back to the next one.
    await page.reload()
    await expect(page.getByTestId('ed-event')).toContainText('Lakeside Park')
    await page.goto('/organizer/event-day?event=not-an-event')
    await expect(page.getByTestId('ed-event')).toContainText(NEXT_EVENT)
  })

  test('tabs work by keyboard; parts that need event-day coordination say so', async ({ page }) => {
    await signInAsOrganizer(page)
    await openEventDay(page)
    const today = page.getByRole('tab', { name: "Today's Events" })
    await expect(today).toHaveAttribute('aria-selected', 'true')
    await today.focus()
    await page.keyboard.press('ArrowRight')
    await expect(page.getByRole('tab', { name: 'Event Timeline' })).toHaveAttribute('aria-selected', 'true')
    await expect(page).toHaveURL(/tab=timeline/)
    await expect(page.getByRole('tabpanel')).toContainText('No events today.')

    await page.keyboard.press('ArrowRight')
    await expect(page.getByTestId('ed-operations-unavailable')).toContainText("Event-day coordination isn’t connected yet.")
    await page.keyboard.press('ArrowRight')
    await expect(page.getByTestId('ed-incidents-unavailable')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Log exception' })).toBeDisabled()
    await page.keyboard.press('End')
    await expect(page.getByTestId('ed-reports')).toBeVisible()
    await page.getByRole('link', { name: 'Open Reports & Analytics' }).click()
    await expect(page).toHaveURL(/\/organizer\/reports$/)

    // Hero actions lead to the right tab and the hub.
    await openEventDay(page)
    await page.getByRole('button', { name: 'Live Operations' }).click()
    await expect(page.getByRole('tab', { name: 'Operations' })).toHaveAttribute('aria-selected', 'true')
    await page.getByRole('button', { name: 'Manage Event Day' }).click()
    await expect(page.getByRole('tab', { name: "Today's Events" })).toHaveAttribute('aria-selected', 'true')
    await expect(page.getByTestId('ed-live-only')).toBeDisabled()
  })

  test('the coordination hub links to existing pages and offers nothing it cannot do', async ({ page }) => {
    await signInAsOrganizer(page)
    await openEventDay(page)
    const hub = page.getByTestId('ed-hub')
    await expect(hub.getByRole('button', { name: /Team Chat/ })).toBeDisabled()
    await hub.getByRole('button', { name: 'Incident Log' }).click()
    await expect(page.getByRole('tab', { name: 'Incidents' })).toHaveAttribute('aria-selected', 'true')
    await hub.getByRole('link', { name: 'Alerts' }).click()
    await expect(page).toHaveURL(/\/organizer\/action-center$/)
  })

  test('a role without the permission sees "View" instead of "Follow Up"', async ({ page }) => {
    await signInAsOrganizer(page)
    await page.route('**/api/v1/auth/session/', async (route) => {
      const response = await route.fetch()
      const session = await response.json()
      session.permissions = (session.permissions ?? []).filter((p: string) => p !== 'readiness.request_update')
      await route.fulfill({ response, json: session })
    })
    await openEventDay(page)
    await page.getByRole('combobox', { name: 'Change selected event' }).selectOption({ label: 'Riverside Cup: Quarter-final · In 9 days' })
    const item = page.getByTestId('ed-decision').filter({ hasText: 'Fire safety certificate' })
    await expect(item.getByRole('link', { name: /^View: / })).toBeVisible()
    await expect(item.getByRole('link', { name: /^Follow up: / })).toHaveCount(0)
  })

  test('a failed load shows the error state, and Try again recovers', async ({ page }) => {
    await signInAsOrganizer(page)
    let fail = true
    // The page asks for the venues with a query (?limit=…, backend P12.13).
    await page.route(/\/api\/v1\/organizer\/venues\/(\?.*)?$/, async (route) => {
      if (fail) {
        await route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ error: { code: 'server_error', message: 'Something went wrong on our side. Please try again.' } }) })
      } else {
        await route.continue()
      }
    })
    await page.goto('/organizer/event-day')
    await expect(page.getByRole('heading', { name: "We couldn't load event-day coordination" })).toBeVisible()
    fail = false
    await page.getByRole('button', { name: 'Try again' }).click()
    await expect(page.getByTestId('ed-event')).toContainText(NEXT_EVENT)
  })

  test('without the events list, the page falls back to events whose venue shares readiness', async ({ page }) => {
    await page.route(/\/api\/v1\/events\/\?/, (route) =>
      route.fulfill({ status: 403, contentType: 'application/json', body: JSON.stringify({ error: { code: 'permission_denied', message: 'Not allowed.' } }) }),
    )
    await signInAsOrganizer(page)
    await openEventDay(page)
    await expect(page.getByTestId('ed-partial')).toContainText('Venues and readiness are live.')
    await expect(page.getByTestId('ed-source')).toContainText('Showing only events whose venue shares readiness with you')
    await expect(page.getByTestId('ed-event')).toContainText(NEXT_EVENT)
  })

  test('the page renders in the dark theme', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('zs.theme', 'dark'))
    await signInAsOrganizer(page)
    await openEventDay(page)
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    const channels = (css: string) => (css.match(/\d+(\.\d+)?/g) ?? []).slice(0, 4).map(Number)
    const card = await page.getByTestId('ed-events').evaluate((el) => getComputedStyle(el).backgroundColor)
    const title = await page.getByRole('heading', { name: "Today's Events" }).evaluate((el) => getComputedStyle(el).color)
    const [r, g, b, alpha = 1] = channels(card)
    expect(alpha).toBeGreaterThan(0.5)
    expect(Math.max(r, g, b)).toBeLessThan(80)
    expect(Math.min(...channels(title).slice(0, 3))).toBeGreaterThan(180)
  })
})

test.describe('event-day coordination (an organizer with events today)', () => {
  test("today's events, figures, decisions and selection, all from live data", async ({ page }) => {
    // Seeding runs backend commands; allow for a cold machine.
    test.setTimeout(120_000)
    const { email } = seedOrganizerWithEventsToday()
    await page.goto('/login')
    await signIn(page, email)
    await expect(page).toHaveURL(/\/organizer\/overview$/)
    await openEventDay(page)

    await expect(page.getByTestId('ed-stat-today')).toContainText('2')
    // The critical stewarding check is overdue: one problem on today's events.
    await expect(page.getByTestId('ed-stat-action')).toContainText('1')
    const rows = page.getByTestId('ed-event-row')
    await expect(rows).toHaveCount(2)
    await expect(rows.nth(0)).toContainText('Day Cup: Morning Match')
    await expect(rows.nth(1)).toContainText('Day Cup: Evening Match')
    await expect(rows.nth(0)).toContainText('Ready')
    await expect(rows.nth(1)).toContainText('Needs Attention')

    // The default event is today's next one to start; it is marked in the table.
    await expect(page.getByTestId('ed-event')).toContainText('Day Cup: Evening Match')
    await expect(page.getByTestId('ed-event-day')).toContainText('Today')
    await expect(rows.nth(1)).toHaveAttribute('aria-current', 'true')

    // Its decisions: the overdue critical check first, then the gate check awaiting review.
    const decisions = page.getByTestId('ed-decision')
    await expect(decisions).toHaveCount(2)
    await expect(decisions.nth(0)).toContainText('Stewarding briefing is overdue')
    await expect(decisions.nth(1)).toContainText('Gate access and entry checks')
    await expect(page.getByTestId('ed-check-venue')).toContainText('1 / 3')
    await expect(page.getByTestId('ed-next')).toContainText('Day Cup: Final')
    await expect(page.getByTestId('ed-next')).toContainText('In 2 days')

    // Selecting another event from the table.
    await rows.nth(0).getByRole('button', { name: 'Coordinate Day Cup: Morning Match' }).click()
    await expect(page).toHaveURL(/event=/)
    await expect(page.getByTestId('ed-event')).toContainText('Day Cup: Morning Match')
    await expect(page.getByTestId('ed-decisions')).toContainText('Nothing needs your decision for this event.')
    await expect(page.getByTestId('ed-check-venue')).toContainText('1 / 1')

    // Filters narrow the table; the timeline lists the day on the viewer's clock.
    await page.getByRole('combobox', { name: 'Readiness' }).selectOption('ready')
    await expect(rows).toHaveCount(1)
    await expect(rows).toContainText('Morning Match')
    await page.getByRole('combobox', { name: 'Readiness' }).selectOption('all')
    await page.getByRole('tab', { name: 'Event Timeline' }).click()
    await expect(page.getByTestId('ed-timeline').locator('li')).toHaveCount(2)
    await expect(page.getByTestId('ed-timeline')).toContainText('your time')

    // Riverside's demo events belong to another organizer and never appear.
    await expect(page.getByText('Riverside Cup')).toHaveCount(0)
  })

  test('an event whose venue has no checklist still appears today', async ({ page }) => {
    test.setTimeout(120_000)
    const { email } = seedOrganizerWithEventWithoutChecklist()
    await page.goto('/login')
    await signIn(page, email)
    await expect(page).toHaveURL(/\/organizer\/overview$/)
    await openEventDay(page)

    await expect(page.getByTestId('ed-stat-today')).toContainText('1')
    const rows = page.getByTestId('ed-event-row')
    await expect(rows).toHaveCount(1)
    await expect(rows).toContainText('Bare Cup: Friendly')
    await expect(rows.getByTestId('ed-no-readiness')).toHaveText('No checklist')
    await expect(page.getByTestId('ed-source')).toHaveCount(0)

    // Selected by default; nothing to decide, and the checklist says why it is empty.
    await expect(page.getByTestId('ed-event')).toContainText('Bare Cup: Friendly')
    await expect(page.getByTestId('ed-decisions')).toContainText('Nothing needs your decision for this event.')
    await expect(page.getByTestId('ed-decisions').getByRole('link', { name: /Open readiness/ })).toHaveCount(0)
    await expect(page.getByTestId('ed-no-checklist')).toBeVisible()
    await expect(page.getByTestId('ed-check-venue')).toContainText('Not available')

    // A readiness filter keeps only events with that readiness.
    await page.getByRole('combobox', { name: 'Readiness' }).selectOption('ready')
    await expect(rows).toHaveCount(0)
    await expect(page.getByText('No events match these filters.')).toBeVisible()
  })
})

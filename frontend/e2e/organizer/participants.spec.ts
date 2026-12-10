// Participating Organizations. The venue organizations hosting the organizer's events are live
// (backend P12.1, from GET /api/v1/organizer/venues/); participation itself (clubs, federations,
// partners, status, contacts, reviews, activity) is backend P5/P12.3, not built yet, so those
// parts show their "not connected" state and the forms report that saving isn't available.
//
// The e2e backend runs seed_demo: Riverside's competition is hosted at five fictional venues
// (backend/accounts/management/demo_readiness.py) in the US (2), UK, Australia and Singapore.
import { expect, test, type Page } from '@playwright/test'
import { NOT_AVAILABLE_ACTION, openNavigation, signInAsOrganizer } from './helpers'

const VENUES_BY_NAME = ['Bayfront Arena', 'Harbour Point Stadium', 'Lakeside Park', 'Northfield Arena', 'Southern Cross Ground']

async function openParticipants(page: Page, query = '') {
  await signInAsOrganizer(page)
  await page.goto(`/organizer/participants${query}`)
  await expect(page.getByRole('heading', { level: 1, name: 'Participating Organizations' })).toBeVisible()
  await expect(page.getByTestId('po-row').first()).toBeVisible()
}

const rows = (page: Page) => page.getByTestId('po-row')
const rowNames = (page: Page) => rows(page).locator('th .org-table__link')

async function expectUnknown(page: Page, testId: string) {
  const card = page.getByTestId(testId)
  await expect(card).toContainText('—')
  await expect(card).toContainText('Not available')
  await expect(card.locator('strong')).not.toContainText(/\d/)
}

test.describe('participating organizations', () => {
  test('opens from the sidebar with the venues hosting your events, and says what is not connected', async ({ page }) => {
    await signInAsOrganizer(page)
    const nav = await openNavigation(page)
    await nav.getByRole('link', { name: 'Participating Organizations' }).click()
    await expect(page).toHaveURL(/\/organizer\/participants$/)
    await expect(page).toHaveTitle('Participating Organizations · Organizer · Zoiko Sports')
    await expect(page.getByTestId('not-connected')).toHaveCount(0)
    await expect(page.getByTestId('po-partial')).toContainText('Venues hosting your events are live.')
    await expect(page.getByTestId('po-updated')).toHaveText(/^Updated /)

    // Figures: real counts where they are known, "—" where participation is needed.
    await expect(page.getByTestId('po-stat-total')).toContainText('5')
    await expect(page.getByTestId('po-stat-total')).toContainText('Venues hosting your events')
    await expect(page.getByTestId('po-stat-countries')).toContainText('4')
    await expectUnknown(page, 'po-stat-confirmed')
    await expectUnknown(page, 'po-stat-pending')

    // One row per venue organization, by name; nothing invented for status or contact.
    await expect(rowNames(page)).toHaveText(VENUES_BY_NAME)
    const harbour = rows(page).filter({ hasText: 'Harbour Point Stadium' })
    await expect(harbour).toContainText('Venue')
    await expect(harbour).toContainText('Registered')
    await expect(harbour).toContainText('Riverside Invitational Cup')
    await expect(harbour).toContainText('United Kingdom')
    await expect(harbour.getByTestId('po-status-unknown')).toContainText('Not available')
    await expect(harbour).toContainText('Not shared')
    await expect(page.getByRole('combobox', { name: 'Status' })).toBeDisabled()
    await expect(page.getByRole('button', { name: 'Export Directory' })).toBeDisabled()

    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(overflow).toBe(0)
  })

  test('filters narrow the directory and stay in the address', async ({ page }) => {
    await openParticipants(page)
    await page.getByRole('combobox', { name: 'Organization type' }).selectOption('club')
    await expect(page).toHaveURL(/type=club/)
    await expect(page.getByTestId('po-directory')).toContainText('No organizations match these filters.')
    await page.getByRole('combobox', { name: 'Organization type' }).selectOption('venue')
    await expect(rows(page)).toHaveCount(5)

    await page.getByRole('combobox', { name: 'Region', exact: true }).selectOption('europe')
    await expect(rowNames(page)).toHaveText(['Harbour Point Stadium'])
    await page.getByRole('combobox', { name: 'Region', exact: true }).selectOption('all')

    const competition = page.getByRole('combobox', { name: 'Competition', exact: true })
    await competition.selectOption({ label: 'Riverside Invitational Cup' })
    await expect(rows(page)).toHaveCount(5)
    await expect(page).toHaveURL(/competition=/)

    await page.goto('/organizer/participants?type=bogus&status=confirmed')
    await expect(rows(page)).toHaveCount(5)
    await expect(page.getByRole('combobox', { name: 'Organization type' })).toHaveValue('all')
  })

  test("an organization's details show what is known and link to its events", async ({ page }) => {
    await openParticipants(page)
    await rows(page).filter({ hasText: 'Northfield Arena' }).getByRole('button', { name: 'Northfield Arena', exact: true }).click()
    await expect(page).toHaveURL(/org=/)
    const drawer = page.getByTestId('po-drawer')
    await expect(drawer).toBeVisible()
    await expect(drawer).toContainText('Registered organization')
    await expect(drawer).toContainText('United States · North America')
    await expect(drawer).toContainText('Riverside Invitational Cup')
    await expect(drawer).toContainText('Not available yet')
    await expect(drawer).toContainText('Not shared with you')
    await expect(drawer.getByTestId('po-hosted').locator('li')).toHaveCount(1)
    await expect(drawer.getByTestId('po-hosted')).toContainText('Riverside Cup: Opening Round')

    // The reload keeps it open; its event leads to Event-Day Coordination.
    await page.reload()
    await expect(page.getByTestId('po-drawer')).toBeVisible()
    await page.getByTestId('po-drawer').getByRole('link', { name: /Event-Day Coordination/ }).click()
    await expect(page).toHaveURL(/\/organizer\/event-day\?event=/)
    await expect(page.getByTestId('ed-event')).toContainText('Riverside Cup: Opening Round')
  })

  test('the row menu leads to venue readiness', async ({ page }) => {
    await openParticipants(page)
    await rows(page).filter({ hasText: 'Lakeside Park' }).getByRole('button', { name: 'Actions for Lakeside Park' }).click()
    await page.getByRole('menuitem', { name: 'View venue readiness' }).click()
    await expect(page).toHaveURL(/\/organizer\/venues\?venue=/)
    await expect(page.getByTestId('venue-drawer')).toContainText('Lakeside Park')
  })

  test('status, reviews and activity say they need participation; breakdowns show only what is known', async ({ page }) => {
    await openParticipants(page)
    await expect(page.getByTestId('po-registration')).toContainText('Registration status appears when participation is connected.')
    await expect(page.getByTestId('po-reviews')).toContainText('Registration reviews appear when participation is connected.')
    await expect(page.getByTestId('po-activity')).toContainText('Activity from participating organizations appears when participation is connected.')

    // Types: venues are known, the other types are not; no misleading 100% bar.
    await expect(page.getByTestId('po-types-venue')).toContainText('5')
    for (const t of ['club', 'federation', 'partner']) await expect(page.getByTestId(`po-types-${t}`)).toContainText('Not available')
    await expect(page.getByTestId('po-types')).toContainText('No complete breakdown yet')

    // Regions: every venue has one, so counts and shares are real.
    await expect(page.getByTestId('po-regions-north-america')).toContainText('2')
    await expect(page.getByTestId('po-regions-north-america')).toContainText('40%')
    await expect(page.getByTestId('po-regions-europe')).toContainText('20%')
    await expect(page.getByTestId('po-regions-asia-pacific')).toContainText('40%')
    await expect(page.getByTestId('po-regions-rest-of-world')).toContainText('0')
    await expect(page.getByTestId('po-regions').getByRole('img')).toHaveAttribute('aria-label', /North America 40%/)
  })

  test('“Add Organization” validates and reports that saving is not available yet', async ({ page }) => {
    await openParticipants(page)
    await page.getByRole('button', { name: 'Add Organization' }).click()
    const dialog = page.getByRole('dialog', { name: 'Add Organization' })
    await expect(dialog).toBeVisible()
    await dialog.getByRole('button', { name: 'Add Organization' }).click()
    await expect(dialog).toContainText('Enter the organization name.')

    await dialog.getByLabel('Organization name').fill('Westbridge Rovers')
    await dialog.getByLabel('Contact email (optional)').fill('not-an-email')
    await dialog.getByRole('button', { name: 'Add Organization' }).click()
    await expect(dialog).toContainText('Enter a valid email address, or leave it empty.')

    await dialog.getByLabel('Contact email (optional)').fill('')
    await dialog.getByRole('button', { name: 'Add Organization' }).click()
    await expect(dialog.getByRole('alert')).toContainText(NOT_AVAILABLE_ACTION)
    // Nothing was added in the browser.
    await dialog.getByRole('button', { name: 'Cancel' }).click()
    await expect(dialog).toBeHidden()
    await expect(rows(page)).toHaveCount(5)
    await expect(page.getByText('Westbridge Rovers')).toHaveCount(0)
  })

  test('“Send Invite” validates and reports that sending is not available yet', async ({ page }) => {
    await openParticipants(page)
    await page.getByRole('button', { name: 'Send Invite' }).click()
    const dialog = page.getByRole('dialog', { name: 'Send Invite' })
    await expect(dialog.getByLabel('Competition')).toHaveValue(/.+/)
    await expect(dialog.getByLabel('Competition').locator('option')).toHaveText(['Riverside Invitational Cup'])
    await dialog.getByRole('button', { name: 'Send Invite' }).click()
    await expect(dialog).toContainText("Enter the email address of the organization's coordinator.")
    await dialog.getByLabel('Coordinator email').fill('coordinator@westbridge.example')
    await dialog.getByRole('button', { name: 'Send Invite' }).click()
    await expect(dialog.getByRole('alert')).toContainText(NOT_AVAILABLE_ACTION)
    await page.keyboard.press('Escape')
    await expect(dialog).toBeHidden()
  })

  test('a failed load shows the error state, and Try again recovers', async ({ page }) => {
    await signInAsOrganizer(page)
    let fail = true
    await page.route(/\/api\/v1\/organizer\/venues\/(\?.*)?$/, async (route) => {
      if (fail) {
        await route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ error: { code: 'server_error', message: 'Something went wrong on our side. Please try again.' } }) })
      } else {
        await route.continue()
      }
    })
    await page.goto('/organizer/participants')
    await expect(page.getByRole('heading', { name: "We couldn't load participating organizations" })).toBeVisible()
    fail = false
    await page.getByRole('button', { name: 'Try again' }).click()
    await expect(rows(page)).toHaveCount(5)
  })

  test('the page renders in the dark theme', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('zs.theme', 'dark'))
    await openParticipants(page)
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    const channels = (css: string) => (css.match(/\d+(\.\d+)?/g) ?? []).slice(0, 4).map(Number)
    const card = await page.getByTestId('po-directory').evaluate((el) => getComputedStyle(el).backgroundColor)
    const title = await page.getByRole('heading', { name: 'Organization Directory' }).evaluate((el) => getComputedStyle(el).color)
    const [r, g, b, alpha = 1] = channels(card)
    expect(alpha).toBeGreaterThan(0.5)
    expect(Math.max(r, g, b)).toBeLessThan(80)
    expect(Math.min(...channels(title).slice(0, 3))).toBeGreaterThan(180)
  })
})

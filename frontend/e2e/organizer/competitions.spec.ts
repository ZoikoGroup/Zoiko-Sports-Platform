// Competitions & Events page.
// No organizer data endpoint exists yet (features/organizer/api/endpoints.ts),
// so pages render their layout with unknown figures and empty lists.
import { expect, test } from '@playwright/test'
import { NOT_CONNECTED, signInAsOrganizer, openNavigation, expectUnknown } from './helpers'

test.describe('competitions & events', () => {
  test('opens from the sidebar with its summary, directory and planning sections', async ({ page }) => {
    await signInAsOrganizer(page)
    const nav = await openNavigation(page)
    await nav.getByRole('link', { name: 'Competitions & Events' }).click()
    await expect(page).toHaveURL(/\/organizer\/competitions$/)
    await expect(page).toHaveTitle('Competitions & Events · Organizer · Zoiko Sports')
    await expect(page.getByRole('heading', { level: 1, name: 'Competitions & Events' })).toBeVisible()
    await expect(page.getByTestId('not-connected')).toBeVisible()

    for (const key of ['stat-active', 'stat-upcoming', 'stat-review', 'planning-total', 'planning-confirmed', 'planning-planning', 'planning-draft']) {
      await expectUnknown(page, key)
    }
    for (const heading of ['Competition Directory', 'Needs Attention', 'Event Planning Summary', 'Recent Update']) {
      await expect(page.getByRole('heading', { name: heading })).toBeVisible()
    }
    await expect(page.getByTestId('competition-row')).toHaveCount(0)
    await expect(page.locator('.org-directory')).toContainText(NOT_CONNECTED)
    await expect(page.locator('.org-attention')).toContainText(NOT_CONNECTED)
    await expect(page.getByText('Illustrative sample data')).toHaveCount(0)

    const nav2 = await openNavigation(page)
    await expect(nav2.getByRole('link', { name: 'Competitions & Events' })).toHaveAttribute('aria-current', 'page')
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(overflow).toBe(0)
  })

  test('a link to an unknown competition opens no details', async ({ page }) => {
    await signInAsOrganizer(page)
    await page.goto('/organizer/competitions?event=evt-anything')
    await expect(page.getByRole('heading', { level: 1, name: 'Competitions & Events' })).toBeVisible()
    await expect(page.getByRole('dialog')).toHaveCount(0)
  })

  test('creating a competition offers the reference sports and countries, validates, then saves it (backend P5.1, P5.6)', async ({ page }) => {
    await signInAsOrganizer(page)
    await page.goto('/organizer/competitions')
    await page.getByRole('link', { name: 'Create Competition' }).click()
    const dialog = page.getByRole('dialog', { name: 'Create Competition' })
    await expect(dialog).toBeVisible()
    await expect(dialog.getByLabel('Competition name')).toBeFocused()
    await expect(dialog.getByTestId('competition-saved-fields')).toContainText('Country and dates are not saved yet')
    // Doc 14's sports by label, the pilot sports first (D-055), and ISO countries by name (P5.1).
    const sport = dialog.getByLabel('Sport')
    await expect(sport).toBeEnabled()
    await expect(sport).toHaveValue('BASKETBALL')
    await expect(sport.locator('optgroup[label="Pilot sports"] option')).toHaveText(['Basketball', 'Soccer (association football)'])
    await expect(sport.locator('option')).toHaveCount(24)
    await expect(dialog.getByLabel('Country').locator('option')).toHaveCount(249)

    const submit = dialog.getByRole('button', { name: 'Create Competition' })
    await submit.click()
    await expect(dialog.getByText('Enter a competition name.')).toBeVisible()
    await expect(dialog.getByText('Choose a start date.')).toBeVisible()

    // A unique name per run (and per viewport): the e2e database is shared by the whole suite.
    const name = `Harbour City Sevens ${Date.now()}`
    await dialog.getByLabel('Competition name').fill(name)
    await sport.selectOption({ label: 'Ice hockey' })
    await dialog.getByLabel('Country').selectOption('AU')
    await dialog.getByLabel('Start date').fill('2027-02-10')
    await dialog.getByLabel('End date').fill('2027-02-01')
    await submit.click()
    await expect(dialog.getByText('The end date must be on or after the start date.')).toBeVisible()
    await dialog.getByLabel('End date').fill('2027-02-12')
    await submit.click()

    // The server created it: the form closes and the page says so (its list connects with P5.7).
    await expect(dialog).toBeHidden()
    await expect(page.getByTestId('competition-created')).toContainText(`${name} was created.`)

    // It is really stored, for Riverside, with the catalogue's sport key.
    const response = await page.request.get('/api/v1/competitions/?page_size=100')
    expect(response.ok()).toBe(true)
    const created = ((await response.json()).results as { name: string; sport: string; status: string }[]).find((c) => c.name === name)
    expect(created).toMatchObject({ sport: 'ICE_HOCKEY', status: 'active' })
  })

  test('a server refusal keeps the form open and says why', async ({ page }) => {
    await signInAsOrganizer(page)
    await page.route('**/api/v1/competitions/', (route) =>
      route.fulfill({
        status: 403,
        contentType: 'application/json',
        body: JSON.stringify({ error: { code: 'permission_denied', message: "You don't have permission to do this." } }),
      }),
    )
    await page.goto('/organizer/competitions?new=competition')
    const dialog = page.getByRole('dialog', { name: 'Create Competition' })
    await dialog.getByLabel('Competition name').fill('Refused Cup')
    await dialog.getByLabel('Start date').fill('2027-02-10')
    await dialog.getByLabel('End date').fill('2027-02-12')
    await dialog.getByRole('button', { name: 'Create Competition' }).click()
    await expect(dialog.getByRole('alert')).toContainText("You don't have permission")
    await expect(dialog.getByLabel('Competition name')).toHaveValue('Refused Cup')
    await expect(page.getByTestId('competition-created')).toHaveCount(0)
  })

  test('creating an event validates the form, then schedules it on the server (backend P5.6, P5.8)', async ({ page }) => {
    await signInAsOrganizer(page)
    // The Overview banner's "Create Event" lands here with the form open.
    await page.getByRole('link', { name: 'Create Event' }).first().click()
    await expect(page).toHaveURL(/\/organizer\/competitions\?new=event$/)
    const dialog = page.getByRole('dialog', { name: 'Create Event' })
    await expect(dialog).toBeVisible()
    // Its choices come from the server: the organizer's competitions and the active venues.
    await expect(dialog.getByLabel('Competition')).toBeEnabled()
    await expect(dialog.getByLabel('Venue')).toContainText('Northfield Arena')

    const submit = dialog.getByRole('button', { name: 'Create Event' })
    await submit.click()
    for (const message of ['Enter an event name.', 'Choose a venue.', 'Enter the city.', 'Choose a date.', 'Choose a start time.']) {
      await expect(dialog.getByText(message)).toBeVisible()
    }

    const name = `All-Star Exhibition ${Date.now()}`
    await dialog.getByLabel('Event name').fill(name)
    await dialog.getByLabel('Venue').selectOption({ label: 'Northfield Arena' })
    await dialog.getByLabel('City').fill('Sacramento')
    // The region follows the country (UN M49), and the country's own zones are offered first.
    await dialog.getByLabel('Country').selectOption('GB')
    await expect(dialog.getByTestId('event-region')).toHaveText('Region: Europe')
    await expect(dialog.getByLabel('Time zone')).toHaveValue('Europe/London')
    await dialog.getByLabel('Country').selectOption('AQ')
    await expect(dialog.getByTestId('event-region')).toHaveText('Region: none (not in a UN M49 region)')
    await dialog.getByLabel('Country').selectOption('US')
    await expect(dialog.getByTestId('event-region')).toHaveText('Region: North America')
    await expect(dialog.getByLabel('Time zone').locator('optgroup[label="Time zones in United States of America"] option').first()).toHaveText('America/New York')
    await dialog.getByLabel('Time zone').selectOption('America/Los_Angeles')
    // 02:30 on 14 March 2027 is skipped in Los Angeles: the clocks go forward.
    await dialog.getByLabel('Date').fill('2027-03-14')
    await dialog.getByLabel('Start time').fill('02:30')
    await submit.click()
    await expect(dialog.getByText("This time doesn't exist in that time zone")).toBeVisible()

    await dialog.getByLabel('Date').fill('2027-03-06')
    await dialog.getByLabel('Start time').fill('19:00')
    await submit.click()
    await expect(dialog).toBeHidden()
    await expect(page.getByTestId('competition-created')).toContainText(`${name} was scheduled in`)

    // Stored as the instant 19:00 in Los Angeles, and listed on its own local day.
    const response = await page.request.get('/api/v1/events/?from=2027-03-06&to=2027-03-06&page_size=100')
    expect(response.ok()).toBe(true)
    const stored = ((await response.json()).results as { name: string }[]).find((e) => e.name === name)
    expect(stored).toMatchObject({ venue: 'Northfield Arena', city: 'Sacramento', region: 'north_america', time_zone: 'America/Los_Angeles', starts_at: '2027-03-07T03:00:00Z', status: 'scheduled' })
  })

  test('a refused event keeps the form open and says why', async ({ page }) => {
    await signInAsOrganizer(page)
    await page.route('**/api/v1/competitions/*/events/', (route) =>
      route.fulfill({
        status: 409,
        contentType: 'application/json',
        body: JSON.stringify({ error: { code: 'competition_closed', message: 'This competition is completed or cancelled.' } }),
      }),
    )
    await page.goto('/organizer/competitions?new=event')
    const dialog = page.getByRole('dialog', { name: 'Create Event' })
    await expect(dialog.getByLabel('Venue')).toContainText('Northfield Arena')
    await dialog.getByLabel('Event name').fill('Refused Round')
    await dialog.getByLabel('Venue').selectOption({ label: 'Northfield Arena' })
    await dialog.getByLabel('City').fill('Sacramento')
    await dialog.getByLabel('Date').fill('2027-05-01')
    await dialog.getByLabel('Start time').fill('18:00')
    await dialog.getByRole('button', { name: 'Create Event' }).click()
    await expect(dialog.getByRole('alert')).toContainText('completed or cancelled')
    await expect(dialog.getByLabel('Event name')).toHaveValue('Refused Round')
  })

  test('the Overview quick action "Create Competition" opens the form', async ({ page }) => {
    await signInAsOrganizer(page)
    await page.getByRole('link', { name: 'Create Competition' }).click()
    await expect(page).toHaveURL(/\/organizer\/competitions\?new=competition$/)
    await expect(page.getByRole('dialog', { name: 'Create Competition' })).toBeVisible()
  })
})

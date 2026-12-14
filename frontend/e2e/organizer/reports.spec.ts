// Reports & Analytics. The competition filter is live (GET /api/v1/competitions/, backend P5.6);
// the figures, trend, regions, insights, saved reports and exports are the reports module
// (backend P12.4) with the Overview counters (P9), not built yet, so they show their
// "not connected" state and the actions report that they aren't available. Nothing is invented.
//
// The e2e backend runs seed_demo: the organizer runs "Riverside Invitational Cup".
import { expect, test, type Page } from '@playwright/test'
import { NOT_AVAILABLE_ACTION, openNavigation, signInAsOrganizer } from './helpers'

async function openReports(page: Page, query = '') {
  await signInAsOrganizer(page)
  await page.goto(`/organizer/reports${query}`)
  await expect(page.getByRole('heading', { level: 1, name: 'Reports & Analytics' })).toBeVisible()
}

const competitionFilter = (page: Page) => page.getByTestId('rp-filters').getByRole('combobox', { name: 'Competition' })
const regionFilter = (page: Page) => page.getByTestId('rp-filters').getByRole('combobox', { name: 'Region' })
const applyFilters = (page: Page) => page.getByRole('button', { name: 'Apply Filters' })

async function expectUnknown(page: Page, testId: string) {
  const card = page.getByTestId(testId)
  await expect(card).toContainText('—')
  await expect(card).toContainText('Not available')
  await expect(card.locator('strong')).not.toContainText(/\d/)
  // No change against the prior period is shown without a figure.
  await expect(card).not.toContainText('vs. prior period')
}

test.describe('reports & analytics', () => {
  test('opens from the sidebar, shows the layout and invents no figures', async ({ page }) => {
    await signInAsOrganizer(page)
    const nav = await openNavigation(page)
    await nav.getByRole('link', { name: 'Reports & Analytics' }).click()
    await expect(page).toHaveURL(/\/organizer\/reports$/)
    await expect(page).toHaveTitle('Reports & Analytics · Organizer · Zoiko Sports')
    await expect(page.getByText('Global Competition Operations / Dashboard 08')).toBeVisible()
    await expect(page.getByTestId('not-connected')).toBeVisible()

    for (const kpi of ['eventsDelivered', 'checkIns', 'onTimeStarts', 'organizations']) {
      await expectUnknown(page, `rp-kpi-${kpi}`)
    }
    await expect(page.getByTestId('rp-kpi-onTimeStarts')).toContainText('On-Time Starts')

    // Every card says what it is waiting for instead of claiming "none".
    await expect(page.getByTestId('rp-trend-empty')).toContainText('The monthly trend appears when Reports & Analytics is connected.')
    await expect(page.locator('.org-rp-chart')).toHaveCount(0)
    await expect(page.getByTestId('rp-regions')).toContainText('Participation by region appears when Reports & Analytics is connected.')
    await expect(page.locator('.org-rp-map__callout')).toHaveCount(0)
    await expect(page.getByTestId('rp-insights')).toContainText('Insights appear')
    await expect(page.getByTestId('rp-saved')).toContainText('Saved reports appear when Reports & Analytics is connected.')
    await expect(page.getByTestId('rp-saved-row')).toHaveCount(0)

    // The scope is what the filters and the session say.
    await expect(page.getByTestId('rp-scope-competitions')).toContainText('All authorized')
    await expect(page.getByTestId('rp-scope-regions')).toContainText('Global')
    await expect(page.getByTestId('rp-scope-time')).toContainText('Event-local where relevant')
    await expect(page.getByTestId('rp-scope-access')).toContainText('Organization-scoped')
    await expect(page.getByTestId('rp-scope-access')).toContainText('Riverside Invitational')

    // The competition filter lists the organizer's real competitions.
    await expect(competitionFilter(page)).toBeEnabled()
    await expect(competitionFilter(page).locator('option')).toContainText(['All Competitions', 'Riverside Invitational Cup'])
    await expect(page.getByTestId('rp-period')).toContainText(/\d+ days, compared with the \d+ days before/)

    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(overflow).toBe(0)
  })

  test('filters apply together, stay in the address and reset', async ({ page }) => {
    await openReports(page)
    await competitionFilter(page).selectOption({ label: 'Riverside Invitational Cup' })
    await regionFilter(page).selectOption('europe')
    // Nothing changes until the filters are applied.
    await expect(page.getByTestId('rp-scope-regions')).toContainText('Global')
    await applyFilters(page).click()

    await expect(page).toHaveURL(/competition=/)
    await expect(page.getByTestId('rp-scope-competitions')).toContainText('Riverside Invitational Cup')
    await expect(page.getByTestId('rp-scope-regions')).toContainText('Europe')
    // The region is the workspace's region scope, shared with the top bar.
    await expect(page.getByRole('button', { name: 'Region: Europe' })).toBeVisible()

    await page.reload()
    await expect(page.getByTestId('rp-scope-competitions')).toContainText('Riverside Invitational Cup')
    await expect(competitionFilter(page)).toHaveValue(/.+/)

    await page.getByRole('button', { name: 'Reset', exact: true }).click()
    await expect(page).toHaveURL(/\/organizer\/reports$/)
    await expect(page.getByTestId('rp-scope-competitions')).toContainText('All authorized')
    await expect(page.getByTestId('rp-scope-regions')).toContainText('Global')
    await expect(competitionFilter(page)).toHaveValue('all')
  })

  test('the date range takes presets and refuses an end before the start', async ({ page }) => {
    await openReports(page)
    const range = page.getByRole('button', { name: /^Date range:/ })
    await range.click()
    const panel = page.getByRole('group', { name: 'Date range' })
    await panel.getByLabel('From').fill('2026-06-10')
    await panel.getByLabel('To').fill('2026-06-01')
    await expect(panel.getByRole('alert')).toHaveText('The start date must be on or before the end date.')
    await expect(applyFilters(page)).toBeDisabled()

    await panel.getByRole('button', { name: 'Last 30 days' }).click()
    await expect(panel).toBeHidden()
    await expect(range).toBeFocused()
    await expect(applyFilters(page)).toBeEnabled()
    await applyFilters(page).click()
    await expect(page).toHaveURL(/from=\d{4}-\d{2}-\d{2}&to=\d{4}-\d{2}-\d{2}/)
    await expect(page.getByTestId('rp-period')).toContainText('30 days, compared with the 30 days before')

    // A period in the address that can't be valid falls back to the default.
    await page.goto('/organizer/reports?from=2026-13-40&to=2026-01-01')
    await expect(page.getByTestId('rp-period')).not.toContainText('2026-13')
    await range.click()
    await page.keyboard.press('Escape')
    await expect(panel).toBeHidden()
  })

  test('"Create Report" validates and reports that saving is not available yet', async ({ page }) => {
    await openReports(page)
    await page.getByRole('button', { name: 'Create Report' }).click()
    const dialog = page.getByRole('dialog', { name: 'Create Report' })
    await expect(dialog).toBeVisible()
    await expect(dialog).toContainText('All authorized competitions · Global')
    await dialog.getByRole('button', { name: 'Create Report' }).click()
    await expect(dialog.getByText('Give the report a name.')).toBeVisible()
    await expect(dialog.getByLabel('Report name')).toBeFocused()

    await dialog.getByLabel('Report name').fill('Monthly delivery')
    await dialog.getByLabel('Report type').selectOption('readiness')
    await dialog.getByRole('button', { name: 'Create Report' }).click()
    await expect(dialog.getByRole('alert')).toContainText(NOT_AVAILABLE_ACTION)
    await dialog.getByRole('button', { name: 'Cancel' }).click()
    await expect(dialog).toBeHidden()
    await expect(page.getByTestId('rp-saved-row')).toHaveCount(0)
  })

  test('"Export Report" reports that exports are not available yet; "View Saved Reports" goes to the list', async ({ page }) => {
    await openReports(page)
    await page.getByRole('button', { name: 'Export Report' }).click()
    const dialog = page.getByRole('dialog', { name: 'Export Report' })
    await expect(dialog.getByLabel('Report', { exact: true })).toHaveValue('')
    await dialog.getByLabel('CSV data').check()
    await dialog.getByRole('button', { name: 'Export', exact: true }).click()
    await expect(dialog.getByRole('alert')).toContainText(NOT_AVAILABLE_ACTION)
    await page.keyboard.press('Escape')
    await expect(dialog).toBeHidden()

    await page.getByRole('button', { name: 'View Saved Reports' }).click()
    await expect(page.getByRole('heading', { name: 'Saved Reports' })).toBeFocused()
  })

  test('"View Details" on the region card opens Participating Organizations', async ({ page }) => {
    await openReports(page)
    await page.getByTestId('rp-regions').getByRole('link', { name: 'View Details' }).click()
    await expect(page).toHaveURL(/\/organizer\/participants$/)
  })

  test('the competition filter says so when competitions cannot be loaded', async ({ page }) => {
    await signInAsOrganizer(page)
    await page.route(/\/api\/v1\/competitions\/\?page_size=100$/, (route) =>
      route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ error: { code: 'server_error', message: 'Something went wrong on our side. Please try again.' } }) }),
    )
    await page.goto('/organizer/reports')
    await expect(competitionFilter(page)).toBeDisabled()
    await expect(competitionFilter(page)).toHaveAttribute('title', 'Your competitions could not be loaded')
    // The rest of the page still works.
    await expect(page.getByTestId('rp-scope-competitions')).toContainText('All authorized')
  })

  test('the page renders in the dark theme', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('zs.theme', 'dark'))
    await openReports(page)
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    const channels = (css: string) => (css.match(/\d+(\.\d+)?/g) ?? []).slice(0, 4).map(Number)
    const card = await page.getByTestId('rp-scope').evaluate((el) => getComputedStyle(el).backgroundColor)
    const title = await page.getByRole('heading', { name: 'Reporting Scope' }).evaluate((el) => getComputedStyle(el).color)
    const [r, g, b, alpha = 1] = channels(card)
    expect(alpha).toBeGreaterThan(0.5)
    expect(Math.max(r, g, b)).toBeLessThan(80)
    expect(Math.min(...channels(title).slice(0, 3))).toBeGreaterThan(180)
  })
})

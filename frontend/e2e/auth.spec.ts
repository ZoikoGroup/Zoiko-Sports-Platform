 import { expect, test, type Page } from '@playwright/test'
import { invitationLinkFromEmail, linkFromEmail } from './mail'
import { manage, organizationId } from './manage'

// Random per run (playwright.config.ts) and seeded into the throwaway backend.
const DEMO_PASSWORD = process.env.E2E_DEMO_PASSWORD!
const NEW_PASSWORD = 'Fresh-Pitch-2026!'

const WORKSPACES = [
  { radio: 'Organization (League / Event)', label: 'Organization', organization: 'Riverside Invitational' },
  { radio: 'Venue (Stadium / Arena)', label: 'Venue', organization: 'Northfield Arena' },
  { radio: 'Team / Club (Sports Team)', label: 'Team / Club', organization: 'Club A' },
  { radio: 'Individual (Participant / Staff)', label: 'Individual', organization: null },
]

async function signIn(page: Page, email: string, password: string, workspace: string) {
  await page.getByRole('radio', { name: workspace }).check()
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign In', exact: true }).click()
}

const uniqueEmail = (prefix: string) => `${prefix}-${Date.now()}-${Math.floor(Math.random() * 1e6)}@example.com`

test.describe('sign in to each of the four workspaces', () => {
  test('Organization lands on the Organizer dashboard', async ({ page }) => {
    await page.goto('/login')
    await signIn(page, 'demo@zoikosports.test', DEMO_PASSWORD, WORKSPACES[0].radio)

     await expect(page).toHaveURL(/\/organizer\/overview$/)
    await expect(page.getByRole('heading', { name: 'Global Competition Operations' })).toBeVisible()
    await page.reload()
    await expect(page.getByRole('heading', { name: 'Global Competition Operations' })).toBeVisible()
    // /workspace is not a dead end for organizers: it forwards to the dashboard.
    await page.goto('/workspace')
    await expect(page).toHaveURL(/\/organizer\/overview$/)
  })

  test('Venue lands on the Venue Readiness page', async ({ page }) => {
    await page.goto('/login')
    await signIn(page, 'demo@zoikosports.test', DEMO_PASSWORD, WORKSPACES[1].radio)

    await expect(page).toHaveURL(/\/venue\/readiness$/)
    await expect(page.getByRole('heading', { level: 1, name: 'Venue Readiness' })).toBeVisible()
    await expect(page.getByTestId('venue-identity')).toContainText('Northfield Arena')
    // /workspace forwards venues to their page, and organizer pages send them home.
    await page.goto('/workspace')
    await expect(page).toHaveURL(/\/venue\/readiness$/)
    await page.goto('/organizer/venues')
    await expect(page).toHaveURL(/\/venue\/readiness$/)
    await page.getByRole('button', { name: 'Sign out' }).click()
    await expect(page).toHaveURL(/\/login$/)
    await page.goto('/venue/readiness')
    await expect(page).toHaveURL(/\/login$/)
  })

  // The other workspaces keep the session summary page.
  for (const workspace of WORKSPACES.slice(2)) {
    test(workspace.label, async ({ page }) => {
      await page.goto('/login')
      await signIn(page, 'demo@zoikosports.test', DEMO_PASSWORD, workspace.radio)

      await expect(page).toHaveURL(/\/workspace$/)
      await expect(page.getByTestId('workspace-type')).toHaveText(workspace.label)
      if (workspace.organization) {
        await expect(page.getByTestId('workspace-organization')).toHaveText(workspace.organization)
      } else {
        await expect(page.getByTestId('workspace-organization')).toHaveCount(0)
      }

      // The session survives a reload (cookie-based) and sign-out ends it.
      await page.reload()
      await expect(page.getByTestId('workspace-type')).toHaveText(workspace.label)
      await page.getByRole('button', { name: 'Sign out' }).click()
      await expect(page).toHaveURL(/\/login$/)
      await page.goto('/workspace')
      await expect(page).toHaveURL(/\/login$/)
    })
  }
})

test.describe('sign-in errors', () => {
  // D-052: the tile must match. A tile the account lacks fails on the login page
  // exactly like a wrong password, revealing nothing about its other workspaces.
  test('a tile the account lacks is refused on the login page like a wrong password', async ({ page }) => {
    await page.goto('/login')
    await signIn(page, 'club@zoikosports.test', DEMO_PASSWORD, 'Venue (Stadium / Arena)')

    const alert = page.getByRole('alert')
    await expect(alert).toHaveText('Incorrect email, password or account type.')
    await expect(alert).toBeFocused()
    await expect(page).toHaveURL(/\/login$/)
    await expect(page.getByLabel('Password', { exact: true })).toHaveValue('')
    await expect(page.getByText(/Club A|Team \/ Club ·|Individual workspace/)).toHaveCount(0)
    // Not signed in.
    await page.goto('/workspace')
    await expect(page).toHaveURL(/\/login$/)

    // The account's own tile signs in; once inside, switching to its other workspaces still works.
    await signIn(page, 'club@zoikosports.test', DEMO_PASSWORD, 'Team / Club (Sports Team)')
    await expect(page).toHaveURL(/\/workspace$/)
    await expect(page.getByTestId('workspace-organization')).toHaveText('Club A')
    await page.getByRole('button', { name: 'Switch workspace' }).click()
    await page.getByRole('button', { name: /^Individual/ }).click()
    await expect(page).toHaveURL(/\/workspace$/)
    await expect(page.getByTestId('workspace-type')).toHaveText('Individual')
    await expect(page.getByTestId('workspace-organization')).toHaveCount(0)
  })

  test('invalid credentials are reported without revealing which part was wrong', async ({ page }) => {
    await page.goto('/login')
    await signIn(page, 'demo@zoikosports.test', 'not-the-password', 'Individual (Participant / Staff)')
    await expect(page.getByRole('alert')).toHaveText('Incorrect email, password or account type.')
    await expect(page.getByLabel('Password', { exact: true })).toHaveValue('')
    await expect(page.getByRole('alert')).toBeFocused()
  })

  test('client-side validation runs before contacting the server', async ({ page }) => {
    await page.goto('/login')
    await page.getByRole('button', { name: 'Sign In', exact: true }).click()
    await expect(page.getByText('Enter a valid email address.')).toBeVisible()
    await expect(page.getByText('Enter your password.')).toBeVisible()
    await expect(page.getByLabel('Email address')).toHaveAttribute('aria-invalid', 'true')
  })

  test('unverified accounts are told to verify', async ({ page }) => {
    const email = uniqueEmail('unverified')
    await page.goto('/register')
    await page.getByLabel('Full name').fill('Una Verified')
    await page.getByLabel('Email address').fill(email)
    await page.getByLabel('Password', { exact: true }).fill(NEW_PASSWORD)
    await page.getByRole('button', { name: 'Create account' }).click()
    await expect(page.getByRole('heading', { name: 'Check your email' })).toBeVisible()

    await page.goto('/login')
    await signIn(page, email, NEW_PASSWORD, 'Individual (Participant / Staff)')
    await expect(page.getByRole('alert')).toContainText('verify your email')
    await page.getByRole('button', { name: 'Resend verification email' }).click()
    await expect(page.getByRole('status')).toContainText("we've sent a new link")
  })
})

test.describe('login page controls', () => {
  test('account types are a keyboard-operable radio group, remembered across visits', async ({ page }) => {
    await page.goto('/login')
    const organization = page.getByRole('radio', { name: 'Organization (League / Event)' })
    await organization.check()
    await organization.focus()
    await page.keyboard.press('ArrowRight')
    await expect(page.getByRole('radio', { name: 'Venue (Stadium / Arena)' })).toBeChecked()
    await page.reload()
    await expect(page.getByRole('radio', { name: 'Venue (Stadium / Arena)' })).toBeChecked()
  })

  test('password visibility toggle', async ({ page }) => {
    await page.goto('/login')
    const password = page.getByLabel('Password', { exact: true })
    await password.fill('secret-value')
    await expect(password).toHaveAttribute('type', 'password')
    await page.getByRole('button', { name: 'Show password' }).click()
    await expect(password).toHaveAttribute('type', 'text')
    await page.getByRole('button', { name: 'Hide password' }).click()
    await expect(password).toHaveAttribute('type', 'password')
  })

  test('single sign-on explains it is not yet available', async ({ page }) => {
    await page.goto('/login')
    const sso = page.getByRole('button', { name: 'Sign in with SSO' })
    await expect(sso).toHaveAccessibleDescription('Not yet available')
    await sso.click()
    await expect(page.getByRole('status')).toContainText("Sign-in with Company SSO isn't available yet")
  })

  test('signed-in visitors are sent to their workspace; deep links return after sign-in', async ({ page }) => {
    await page.goto('/workspace')
    await expect(page).toHaveURL(/\/login$/)
    await signIn(page, 'venue@zoikosports.test', DEMO_PASSWORD, 'Venue (Stadium / Arena)')
    await expect(page).toHaveURL(/\/venue\/readiness$/)
    await page.goto('/login')
    await expect(page).toHaveURL(/\/venue\/readiness$/)
  })
})

test.describe('account lifecycle', () => {
  test('register, verify by email link, then sign in as Individual', async ({ page }) => {
    const email = uniqueEmail('new')
    await page.goto('/login')
    await page.getByRole('link', { name: 'Create an account' }).click()
    await page.getByLabel('Full name').fill('Nia New')
    await page.getByLabel('Email address').fill(email)
    await page.getByLabel('Password', { exact: true }).fill(NEW_PASSWORD)
    await page.getByRole('button', { name: 'Create account' }).click()
    await expect(page.getByText(`We've sent a verification link to ${email}`)).toBeVisible()

    await page.goto(await linkFromEmail(email, '/verify-email'))
    await expect(page.getByRole('heading', { name: 'Email verified' })).toBeVisible()
    await page.getByRole('link', { name: 'Go to sign in' }).click()

    await signIn(page, email, NEW_PASSWORD, 'Individual (Participant / Staff)')
    await expect(page.getByTestId('workspace-type')).toHaveText('Individual')
  })

  test('weak passwords are rejected by the server with a field message', async ({ page }) => {
    await page.goto('/register')
    await page.getByLabel('Full name').fill('Wes Weak')
    await page.getByLabel('Email address').fill(uniqueEmail('weak'))
    await page.getByLabel('Password', { exact: true }).fill('1234567890')
    await page.getByRole('button', { name: 'Create account' }).click()
    // Django's validators flag it (too common / entirely numeric / too similar to the email).
    await expect(page.locator('.field__error')).toHaveText(/password is (too common|entirely numeric|too similar)/)
    await expect(page.getByRole('alert')).toHaveText('Please correct the highlighted fields.')
  })

  test('forgot password, reset by email link, then sign in with the new password', async ({ page }) => {
    // Use a fresh verified account so the shared demo logins are never changed.
    const email = uniqueEmail('reset')
    await page.goto('/register')
    await page.getByLabel('Full name').fill('Rae Reset')
    await page.getByLabel('Email address').fill(email)
    await page.getByLabel('Password', { exact: true }).fill(NEW_PASSWORD)
    await page.getByRole('button', { name: 'Create account' }).click()
    await page.goto(await linkFromEmail(email, '/verify-email'))
    await expect(page.getByRole('heading', { name: 'Email verified' })).toBeVisible()

    await page.goto('/login')
    await page.getByRole('link', { name: 'Forgot password?' }).click()
    await page.getByLabel('Email address').fill(email)
    await page.getByRole('button', { name: 'Send reset link' }).click()
    await expect(page.getByRole('status')).toContainText("If an account exists for that email, we've sent a link")

    const resetLink = await linkFromEmail(email, '/reset-password')
    await page.goto(resetLink)
    await page.getByLabel('New password', { exact: true }).fill('Second-Half-2026!')
    await page.getByLabel('Confirm new password').fill('Second-Half-2026!')
    await page.getByRole('button', { name: 'Update password' }).click()
    await expect(page.getByRole('heading', { name: 'Password updated' })).toBeVisible()

    // The link is single-use.
    await page.goto(resetLink)
    await page.getByLabel('New password', { exact: true }).fill('Third-Half-2026!')
    await page.getByLabel('Confirm new password').fill('Third-Half-2026!')
    await page.getByRole('button', { name: 'Update password' }).click()
    await expect(page.getByRole('alert')).toContainText('invalid or has expired')

    await page.goto('/login')
    await signIn(page, email, 'Second-Half-2026!', 'Individual (Participant / Staff)')
    await expect(page.getByTestId('workspace-type')).toHaveText('Individual')
  })
})

test.describe('invitations', () => {
  test('an invited person signs in, accepts and lands in the organization workspace', async ({ page }) => {
    const email = uniqueEmail('invitee')
    await page.goto('/register')
    await page.getByLabel('Full name').fill('Ivy Invitee')
    await page.getByLabel('Email address').fill(email)
    await page.getByLabel('Password', { exact: true }).fill(NEW_PASSWORD)
    await page.getByRole('button', { name: 'Create account' }).click()
    await page.goto(await linkFromEmail(email, '/verify-email'))
    await expect(page.getByRole('heading', { name: 'Email verified' })).toBeVisible()

    // A Zoiko operator invites the address to Club A (tokens are emailed, never printed).
    const output = manage('organizations', 'invite', organizationId('Club A'), '--email', email, '--role', 'team_coordinator')
    expect(output).toContain('emailed')
    const link = await invitationLinkFromEmail(email)

    await page.goto(link)
    await expect(page.getByRole('heading', { name: "You're invited" })).toBeVisible()
    await expect(page.getByTestId('invitation-organization')).toHaveText('Club A')
    // The token leaves the address bar once read.
    await expect(page).toHaveURL(/\/invitations\/accept$/)

    await page.getByRole('button', { name: 'Sign in to accept' }).click()
    await signIn(page, email, NEW_PASSWORD, 'Individual (Participant / Staff)')
    await expect(page).toHaveURL(/\/invitations\/accept$/)
    await page.getByRole('button', { name: 'Accept invitation' }).click()

    await expect(page).toHaveURL(/\/workspace$/)
    await expect(page.getByTestId('workspace-type')).toHaveText('Team / Club')
    await expect(page.getByTestId('workspace-organization')).toHaveText('Club A')

    // Single use.
    await page.goto(link)
    await expect(page.getByRole('status').filter({ hasText: 'already been used' })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Accept invitation' })).toHaveCount(0)
  })

  test('an invitation cannot be accepted by a different account', async ({ page }) => {
    const email = uniqueEmail('intended')
    manage('organizations', 'invite', organizationId('Northfield Arena'), '--email', email, '--role', 'venue_contributor')
    await page.goto(await invitationLinkFromEmail(email))
    await expect(page.getByTestId('invitation-organization')).toHaveText('Northfield Arena')
    await page.getByRole('button', { name: 'Sign in to accept' }).click()
    await signIn(page, 'individual@zoikosports.test', DEMO_PASSWORD, 'Individual (Participant / Staff)')
    await page.getByRole('button', { name: 'Accept invitation' }).click()
    await expect(page.getByRole('alert')).toContainText('sent to a different email address')
  })
})

test.describe('responsive layout', () => {
  test('no horizontal scrolling, brand and all four options visible', async ({ page }, testInfo) => {
    await page.goto('/login')
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(overflow).toBe(0)

    await expect(page.getByRole('img', { name: 'Zoiko Sports', exact: true })).toBeVisible()
    await expect(page.locator('.card-header__mark')).toBeVisible()
    for (const { radio } of WORKSPACES) {
      const tile = page.locator('label.account-type', { has: page.getByRole('radio', { name: radio }) })
      await tile.scrollIntoViewIfNeeded()
      await expect(tile).toBeInViewport({ ratio: 1 })
    }

    const isDesktop = testInfo.project.name === 'desktop'
    // Desktop draws the stadium plate behind the artboard; smaller screens frame the
    // athletes in the in-flow stage and the plate resolves to a 1×1 placeholder, so
    // the large artwork is never downloaded on phones.
    const plate = page.locator('.auth-plate')
    await expect
      .poll(() => plate.evaluate((img: HTMLImageElement) => img.complete && img.currentSrc))
      .toMatch(isDesktop ? /stadium-wide(-1360)?.*\.(webp|jpg)/ : /^data:image\/gif/)
    await expect(page.locator('.auth-stage')).toBeVisible({ visible: !isDesktop })
    await page.screenshot({ path: testInfo.outputPath('login.png'), fullPage: true })
  })
})

test.describe('reference layout (desktop)', () => {
  // Boxes measured on the 1672×941 reference design, in 1600×900 artboard units
  // (1 unit = 1.045 px): [x, top, right, bottom]. The brand logo is the official
  // artwork drawn at the reference logo's width, so its box is the artwork's.
  const REFERENCE: Record<string, [number, number, number, number]> = {
    '.auth-card': [950, 87, 1532, 752],
    '.auth-intro__logo': [80, 60, 368, 145],
    '.auth-intro__headline': [80, 182, 475, 333],
    '.auth-features': [80, 464, 356, 693],
    '.account-types': [980, 275, 1504, 353],
    '.auth-form__submit': [997, 564, 1490, 612],
    '.sso__button': [995, 651, 1492, 690],
  }
  // In reference px. Font sizes round to whole device pixels, so scaled
  // viewports drift slightly more than the 1:1 design (±3px at 1600×900).
  const TOLERANCE = 6

  for (const viewport of [
    { width: 1600, height: 900, scale: 1 },
    { width: 1920, height: 1080, scale: 1.2 },
    { width: 1280, height: 720, scale: 0.8 },
  ]) {
    test(`matches the reference geometry at ${viewport.width}×${viewport.height}`, async ({ page }, testInfo) => {
      test.skip(testInfo.project.name !== 'desktop', 'desktop artboard only')
      await page.setViewportSize(viewport)
      await page.goto('/login')
      await page.evaluate(() => document.fonts.ready)
      for (const [selector, [x, top, right, bottom]] of Object.entries(REFERENCE)) {
        const box = (await page.locator(selector).first().boundingBox())!
        const s = viewport.scale
        const actual = [box.x, box.y, box.x + box.width, box.y + box.height].map((v) => v / s)
        actual.forEach((value, i) =>
          expect(Math.abs(value - [x, top, right, bottom][i]), `${selector} edge ${i}: ${value.toFixed(1)}`).toBeLessThanOrEqual(TOLERANCE),
        )
      }
      // The whole composition fits: nothing scrolls.
      expect(await page.evaluate(() => document.documentElement.scrollHeight - innerHeight)).toBeLessThanOrEqual(0)
    })
  }

  test('nothing shifts while the page loads (cumulative layout shift)', async ({ page }) => {
    await page.addInitScript(() => {
      const w = window as unknown as { __cls: number }
      w.__cls = 0
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries() as unknown as { value: number; hadRecentInput: boolean }[]) {
          if (!entry.hadRecentInput) w.__cls += entry.value
        }
      }).observe({ type: 'layout-shift', buffered: true })
    })
    await page.goto('/login')
    await page.locator('.auth-card').waitFor()
    await page.evaluate(() => document.fonts.ready)
    await page.waitForTimeout(1500) // session/config requests and image decoding settle
    const cls = await page.evaluate(() => (window as unknown as { __cls: number }).__cls)
    // Google's "good" threshold is 0.1; the sign-in screen should be essentially static.
    expect(cls).toBeLessThan(0.05)
  })

  for (const viewport of [
    { width: 1850, height: 958 }, // 1920×1080 screen minus browser chrome
    { width: 2560, height: 1080 }, // 21:9
  ]) {
    test(`wider than 16:9 keeps the reference edge margins at ${viewport.width}×${viewport.height}`, async ({ page }, testInfo) => {
      test.skip(testInfo.project.name !== 'desktop', 'desktop artboard only')
      await page.setViewportSize(viewport)
      await page.goto('/login')
      await page.evaluate(() => document.fonts.ready)
      const u = viewport.height / 900 // height-limited on wide screens
      const [logo, card, board] = await Promise.all(
        ['.auth-intro__logo', '.auth-card', '.auth-board'].map((s) => page.locator(s).boundingBox()),
      )
      // Brand column 80 from the left edge, card 68 from the right, card top 87 — as in the reference.
      expect(Math.abs(logo!.x / u - 80)).toBeLessThanOrEqual(2)
      expect(Math.abs((viewport.width - card!.x - card!.width) / u - 68)).toBeLessThanOrEqual(2)
      expect(Math.abs(card!.y / u - 87)).toBeLessThanOrEqual(2)
      // The board spans the whole width: no side bands where the shading or artwork stops.
      expect(board!.x).toBeLessThanOrEqual(0)
      expect(board!.x + board!.width).toBeGreaterThanOrEqual(viewport.width)
    })
  }

  test('the layout stays put while scrolling a short window', async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== 'desktop', 'desktop artboard only')
    // Shorter than the artboard's minimum scale: the page scrolls, and the
    // background must move with the content (no parallax drift under the card).
    await page.setViewportSize({ width: 1400, height: 560 })
    await page.goto('/login')
    const gap = async () => {
      const [card, plate] = await Promise.all([page.locator('.auth-card').boundingBox(), page.locator('.auth-plate').boundingBox()])
      return { dx: card!.x - plate!.x, dy: card!.y - plate!.y }
    }
    const before = await gap()
    await page.mouse.wheel(0, 400)
    await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(0)
    expect(await gap()).toEqual(before)
  })
})

test.describe('theme follows the system preference', () => {
  // The card's light and dark backgrounds are stacked layers; the theme makes one opaque.
  const cardBackground = (page: Page) =>
    page.locator('.auth-card').evaluate((el) => {
      const light = getComputedStyle(el, '::before')
      const dark = getComputedStyle(el, '::after')
      return Number(light.opacity) === 1 ? light.backgroundImage : dark.backgroundImage
    })
  const titleColor = (page: Page) =>
    page.getByRole('heading', { name: 'Welcome back' }).evaluate((el) => getComputedStyle(el).color)
  // White on the light card, a near-transparent wash on the dark card.
  const ssoBackground = (page: Page) =>
    page.getByRole('button', { name: 'Sign in with SSO' }).evaluate((el) => getComputedStyle(el).backgroundColor)

  test('light system theme shows the reference light card', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' })
    await page.goto('/login')
    expect(await cardBackground(page)).toContain('rgba(255, 255, 255, 0.97)')
    expect(await titleColor(page)).toBe('rgb(17, 19, 46)')
    expect(await ssoBackground(page)).toBe('rgb(255, 255, 255)')
  })

  test('dark system theme shows the dark card', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'dark' })
    await page.goto('/login')
    expect(await cardBackground(page)).toContain('rgba(14, 22, 64, 0.86)')
    expect(await titleColor(page)).toBe('rgb(255, 255, 255)')
    expect(await ssoBackground(page)).toBe('rgba(255, 255, 255, 0.02)')
  })

  test('switching the system theme restyles the page live, without a reload', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' })
    await page.goto('/login')
    // Typed input must survive the switch, proving there was no reload.
    await page.getByLabel('Email address').fill('still-here@example.com')
    await page.evaluate(() => ((window as unknown as { __marker: boolean }).__marker = true))

    await page.emulateMedia({ colorScheme: 'dark' })
    await expect.poll(() => titleColor(page)).toBe('rgb(255, 255, 255)')
    await expect.poll(() => cardBackground(page)).toContain('rgba(14, 22, 64, 0.86)')

    await page.emulateMedia({ colorScheme: 'light' })
    await expect.poll(() => titleColor(page)).toBe('rgb(17, 19, 46)')
    await expect.poll(() => cardBackground(page)).toContain('rgba(255, 255, 255, 0.97)')

    await expect(page.getByLabel('Email address')).toHaveValue('still-here@example.com')
    expect(await page.evaluate(() => (window as unknown as { __marker?: boolean }).__marker)).toBe(true)
  })
})

test.describe('theme toggle', () => {
  const theme = (page: Page) => page.evaluate(() => document.documentElement.dataset.theme)
  const option = (page: Page, name: string) => page.getByRole('radio', { name })
  const choose = (page: Page, name: string) => option(page, name).check()

  test('starts on "system" and shows Light, System and Dark side by side', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'dark' })
    await page.goto('/login')
    await expect(option(page, 'Match system theme')).toBeChecked()
    expect(await theme(page)).toBe('dark')
    // All three are visible without hovering, as in the reference design.
    for (const name of ['Light theme', 'Match system theme', 'Dark theme']) {
      await expect(page.locator('.theme-toggle__option', { has: option(page, name) })).toBeVisible()
    }
  })

  test('a manual choice overrides the system theme and persists across reloads', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' })
    await page.goto('/login')
    await choose(page, 'Dark theme')
    await expect.poll(() => theme(page)).toBe('dark')

    await page.reload()
    await expect(option(page, 'Dark theme')).toBeChecked()
    expect(await theme(page)).toBe('dark')

    // The system changing does not override a manual choice.
    await page.emulateMedia({ colorScheme: 'light' })
    await page.waitForTimeout(300)
    expect(await theme(page)).toBe('dark')
  })

  test('"system" follows the operating system again, live', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' })
    await page.goto('/login')
    await choose(page, 'Dark theme')
    await choose(page, 'Match system theme')
    await expect.poll(() => theme(page)).toBe('light')
    expect(await page.evaluate(() => localStorage.getItem('zs.theme'))).toBeNull()

    await page.emulateMedia({ colorScheme: 'dark' })
    await expect.poll(() => theme(page)).toBe('dark')
  })

  test('the theme is applied before first paint (no flash)', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('zs.theme', 'dark'))
    await page.emulateMedia({ colorScheme: 'light' })
    // Block the app bundle entirely: only the inline <head> script can set the
    // theme, proving it is applied before any app code (and before first paint).
    await page.route(/\/assets\/.*\.js$/, (route) => route.abort())
    await page.goto('/login', { waitUntil: 'domcontentloaded' })
    expect(await page.evaluate(() => document.getElementById('root')!.childElementCount)).toBe(0)
    expect(await theme(page)).toBe('dark')
  })

  test('keyboard: arrow keys move between options', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' })
    await page.goto('/login')
    await option(page, 'Match system theme').focus()
    await page.keyboard.press('ArrowRight')
    await expect(option(page, 'Dark theme')).toBeChecked()
    await expect.poll(() => theme(page)).toBe('dark')
    await page.keyboard.press('ArrowLeft')
    await page.keyboard.press('ArrowLeft')
    await expect(option(page, 'Light theme')).toBeChecked()
    await expect.poll(() => theme(page)).toBe('light')
  })

  test('switching theme moves nothing else on the page', async ({ page }) => {
    await page.goto('/login')
    await page.locator('.auth-card').waitFor()
    const where = () =>
      page.evaluate(() =>
        ['.theme-toggle', '.lang-select', '.auth-card'].map((sel) => {
          const r = document.querySelector(sel)!.getBoundingClientRect()
          return [Math.round(r.x), Math.round(r.y), Math.round(r.width)]
        }),
      )
    const before = await where()
    await choose(page, 'Dark theme')
    await expect.poll(() => theme(page)).toBe('dark')
    await choose(page, 'Light theme')
    await expect.poll(() => theme(page)).toBe('light')
    expect(await where()).toEqual(before)
  })

  test('touch: one tap switches the theme; each option is a 44px target', async ({ page }, testInfo) => {
    test.skip(testInfo.project.name === 'desktop', 'touch projects only')
    await page.emulateMedia({ colorScheme: 'light' })
    await page.goto('/login')
    await page.locator('.theme-toggle__option', { has: option(page, 'Dark theme') }).tap()
    await expect.poll(() => theme(page)).toBe('dark')
    const boxes = await page.locator('.theme-toggle__option').evaluateAll((els) =>
      els.map((e) => {
        const r = e.getBoundingClientRect()
        return Math.min(r.width, r.height)
      }),
    )
    for (const side of boxes) expect(side).toBeGreaterThanOrEqual(44)
  })
})

import { ArrowLeftRight, LoaderCircle, LogOut } from 'lucide-react'
import { Suspense } from 'react'
import { Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../../auth/AuthContext'
import { CHOOSE_WORKSPACE, roleLabel, VENUE_HOME } from '../../auth/roles'
import { ThemeToggle } from '../../components/ThemeToggle'
import { StadiumIcon } from '../../components/icons'
import type { Notification } from '../notifications/api'
import { NotificationBell } from '../notifications/NotificationBell'
import '../organizer/organizer.css'
import './venue.css'

/**
 * Where a notification opens in the Venue Workspace: that event's checklist on Venue Readiness;
 * an event's own notice (e.g. it was canceled) opens the venue's home page.
 */
function venueNotificationPath(n: Notification): string | null {
  if (n.target.type === 'readiness') return `${VENUE_HOME}?event=${encodeURIComponent(n.target.id)}`
  if (n.target.type === 'event') return VENUE_HOME
  return null
}

/**
 * Venue Workspace frame (backend P12.11, P12.5): a top bar with the venue, the person's role,
 * workspace switching and sign-out, around the routed page. It shares the Organizer
 * Workspace's look (organizer.css) without its sidebar: the venue has one page so far.
 */
export function VenueLayout() {
  const { session, logout } = useAuth()
  const navigate = useNavigate()
  if (!session?.authenticated || !session.context) throw new Error('Venue workspace rendered without a workspace')
  const context = session.context

  async function signOut() {
    await logout().catch(() => undefined)
    navigate('/login', { replace: true })
  }

  return (
    <div className="org-shell vn-shell">
      <a className="org-skip" href="#vn-main">
        Skip to content
      </a>
      <header className="vn-topbar">
        <span className="vn-topbar__brand">
          <StadiumIcon size={26} />
          <span>
            <strong>Zoiko Sports</strong>
            <span className="vn-topbar__workspace">Venue Workspace</span>
          </span>
        </span>
        <span className="vn-topbar__who" data-testid="venue-identity">
          <strong>{context.organization?.name}</strong>
          <span>
            {session.user.full_name || session.user.email} · {roleLabel(context)}
          </span>
        </span>
        <span className="vn-topbar__actions">
          <NotificationBell pathFor={venueNotificationPath} navigate={navigate} />
          <ThemeToggle />
          {session.contexts.length > 1 && (
            <button type="button" className="org-btn org-btn--secondary" onClick={() => navigate(CHOOSE_WORKSPACE)}>
              <ArrowLeftRight size={18} aria-hidden="true" />
              Switch workspace
            </button>
          )}
          <button type="button" className="org-btn org-btn--secondary" onClick={() => void signOut()}>
            <LogOut size={18} aria-hidden="true" />
            Sign out
          </button>
        </span>
      </header>
      <main id="vn-main" className="vn-main" tabIndex={-1}>
        <Suspense
          fallback={
            <div className="org-loading" role="status">
              <LoaderCircle className="btn__spinner" size={28} aria-hidden="true" />
              <span className="visually-hidden">Loading</span>
            </div>
          }
        >
          <Outlet />
        </Suspense>
      </main>
    </div>
  )
}

import type { Session, SignedInSession, WorkspaceContext } from '../api/auth'
import { accountTypeLabel } from './accountTypes'

/** Landing page of the Organizer Workspace. */
export const ORGANIZER_HOME = '/organizer/overview'
/** Landing page of the Venue Workspace (backend P12.11, P12.5). */
export const VENUE_HOME = '/venue/readiness'
/** Where a signed-in person without an active workspace picks one (or learns they have none). */
export const CHOOSE_WORKSPACE = '/choose-workspace'

/**
 * Acting for an organizer organization. The server resolves the context from a
 * verified membership; this check only keeps the client from showing organizer
 * screens on another context. (UI routing only: data endpoints enforce access.)
 */
export const isOrganizer = (session: SignedInSession) =>
  session.context?.account_type === 'organization' && session.context.organization?.kind === 'organizer'

/** Acting for a venue organization (UI routing only, like isOrganizer). */
export const isVenue = (session: SignedInSession) => session.context?.organization?.kind === 'venue'

/** Where a signed-in user lands: organizers and venues get their dashboards, others the workspace page. */
export function homePathFor(session: Session): string {
  if (!session.authenticated) return '/login'
  if (!session.context) return CHOOSE_WORKSPACE
  if (isOrganizer(session)) return ORGANIZER_HOME
  return isVenue(session) ? VENUE_HOME : '/workspace'
}

/** "Organizer · Riverside Invitational", "Individual". */
export function contextLabel(context: WorkspaceContext): string {
  const workspace = context.account_type === 'organization' ? 'Organizer' : accountTypeLabel(context.account_type)
  return context.organization ? `${workspace} · ${context.organization.name}` : workspace
}

export const humanizeRole = (role: string | null) =>
  role ? role.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase()) : ''

/** The role's name from the server's catalogue ("Venue manager"), else a readable form of its code. */
export const roleLabel = (context: Pick<WorkspaceContext, 'role' | 'role_name'>) =>
  context.role_name ?? humanizeRole(context.role)

/** Whether the active workspace's role grants `permission` (show only actions the server will allow). */
export const hasPermission = (session: Session | null, permission: string) =>
  Boolean(session?.authenticated && session.permissions.includes(permission))

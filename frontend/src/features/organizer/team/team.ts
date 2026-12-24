/**
 * Team & Access helpers: directory filters, labels and the permissions that decide which
 * actions the signed-in member sees (session permissions from the server's role catalogue).
 */
import type { Session } from '../../../api/auth'
import { hasPermission } from '../../../auth/roles'
import type { AccessRequest, AccessRequestKind, AccessRequestStatus, MemberStatus, RegionId, TeamMember, TeamRole } from '../api/types'
import { REGION_LABELS } from '../format'

export const MEMBER_STATUSES: MemberStatus[] = ['active', 'invited', 'suspended']

export const MEMBER_STATUS_LABELS: Record<MemberStatus, string> = {
  active: 'Active',
  invited: 'Invited',
  suspended: 'Suspended',
}

export const isMemberStatus = (value: string | null): value is MemberStatus => MEMBER_STATUSES.includes(value as MemberStatus)

export const REQUEST_TITLES: Record<AccessRequestKind, string> = {
  'role-change': 'Role change approval',
  invitation: 'Invitation approval',
  'access-request': 'Access request',
  'ownership-transfer': 'Ownership transfer',
}

export const REQUEST_STATUS_LABELS: Record<AccessRequestStatus, string> = {
  'awaiting-nominee': 'Waiting for the nominee',
  pending: 'Waiting for a decision',
  approved: 'Approved',
  declined: 'Declined',
  canceled: 'Canceled',
  expired: 'Expired',
}

/** What a request asks for: "Venue lead, Readiness reviewer", or the ownership. */
export function requestScope(r: Pick<AccessRequest, 'kind' | 'roles'>): string {
  if (r.kind === 'ownership-transfer') return 'Owner of the organization'
  return r.roles.map((role) => role.name).join(', ') || 'No roles'
}

/** Role codes in a stable order: the ones kept from `current` first (primary first), then new ones in catalogue order. */
export function orderRoles(selected: Set<string>, current: string[], catalogue: TeamRole[]): string[] {
  const kept = current.filter((code) => selected.has(code))
  const added = catalogue.map((r) => r.code).filter((code) => selected.has(code) && !kept.includes(code))
  return [...kept, ...added]
}

/** "All regions", "North America" or "Multiple". */
export function regionText(regions: RegionId[]): string {
  if (regions.length === 0) return 'All regions'
  return regions.length === 1 ? REGION_LABELS[regions[0]] : 'Multiple'
}

export interface DirectoryFilters {
  query: string
  role: string | null
  competition: string | null
  group: string | null
  status: MemberStatus | null
}

export const NO_FILTERS: DirectoryFilters = { query: '', role: null, competition: null, group: null, status: null }

/** Every role a member holds, primary first: "Venue lead, Readiness reviewer". */
export const roleNames = (m: Pick<TeamMember, 'roles'>): string => m.roles.map((r) => r.name).join(', ')

/** Members matching the filters. A member whose grants cover every competition matches any competition. */
export function filterMembers(members: TeamMember[], f: DirectoryFilters): TeamMember[] {
  const query = f.query.trim().toLowerCase()
  return members.filter(
    (m) =>
      (!query ||
        [m.name, m.email, m.title ?? '', ...m.roles.map((r) => r.name), m.group?.name ?? ''].some((text) => text.toLowerCase().includes(query))) &&
      (!f.role || m.roles.some((r) => r.code === f.role)) &&
      (!f.group || m.group?.id === f.group) &&
      (!f.status || m.status === f.status) &&
      (!f.competition || m.competitions.length === 0 || m.competitions.some((c) => c.id === f.competition)),
  )
}

/** What the signed-in member's role allows on this page (the server enforces the same rules). */
export function teamPermissions(session: Session | null) {
  return {
    /** See the members and their roles. */
    view: hasPermission(session, 'membership.view'),
    /** Invite people and withdraw invitations. */
    invite: hasPermission(session, 'invitation.manage'),
    /** Change roles, approve access requests and remove access. */
    manage: hasPermission(session, 'membership.manage'),
    /** Read the organization's activity feed. */
    activity: hasPermission(session, 'activity.view'),
  }
}

export type TeamPermissions = ReturnType<typeof teamPermissions>

/** "Review by Nov 16 · 6:00 PM PST", in the given zone or the browser's. */
export function dueText(iso: string, timeZone?: string): string {
  const instant = new Date(iso)
  const day = new Intl.DateTimeFormat('en-US', { timeZone, month: 'short', day: 'numeric' }).format(instant)
  const time = new Intl.DateTimeFormat('en-US', { timeZone, hour: 'numeric', minute: '2-digit', timeZoneName: 'short' }).format(instant)
  return `Review by ${day} · ${time}`
}

export const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

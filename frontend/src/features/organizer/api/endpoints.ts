/**
 * Backend operations behind every Organizer screen and action.
 *
 * An entry is filled in when its backend phase delivers it (backend/docs/roadmap).
 * Until then it is `null`: the matching screen shows its "not connected" state and
 * the action reports that it is not available; nothing is simulated in the browser.
 *
 * Connected: Venues & Readiness (backend P12.1, decision D-047; filters, totals and the details
 * read per readiness record from P12.13). The Event-Day page also
 * reads `venues` (readiness) and `eventsByDate` (events) until `eventDay` exists (backend P12.2), and
 * Participating Organizations lists the venues from `venues` until `participants` exists.
 * `createCompetition` and `createEvent` are connected (backend P5.6; the competition's place, zone,
 * season and dates and events at venue records with P5.2), and the Create Event form reads its choices
 * from `competitionOptions`, `venueOptions` (P5.8) and `venueRecords` (P5.2); `createVenueRecord` adds
 * a venue that is not on the platform yet. Both create forms offer the sports, countries, subdivisions
 * and time zones of the reference data (`sports`, `countries`, `country`, P5.1). The Competitions
 * page's list waits for its screen endpoint (P5.7). `eventsByDate` (P5.8) lists the
 * organizer's events by local date; the Event-Day page lists today's events from it.
 * `readinessSetupOptions` and `setUpReadiness` give an upcoming event's venue its checklist (P12.12).
 * Reports & Analytics reads its competition filter from `competitionOptions`; its figures, saved
 * reports and exports wait for the reports module (P12.4) and the Overview counters (P9).
 * Team & Access reads its members, invitations, roles (as permission groups) and the roles the
 * signed-in member may give from `teamAccess` (P12.16), "Recent Access Activity" from `activityFeed`
 * (P4.4, kind filter P4.6) and its competition filter from `competitionOptions`. Inviting,
 * withdrawing, resending, changing roles, ending access, access requests, ownership transfer and
 * the password step-up before a privileged grant are connected (P12.3, D-058).
 *
 * To connect a screen: set its entry, and if the agreed response differs from
 * the view model in types.ts, map it in organizerApi.ts.
 */
import type { Operation, OperationFor } from '../../../api/resource'

interface OrganizerEndpoints {
  // Reads, one per screen.
  overview: Operation | null
  actionCenter: Operation | null
  competitions: Operation | null
  fixtures: Operation | null
  /** The Venues & Readiness screen for a query string ("" or "?region=europe&…"). */
  venues: OperationFor<[query: string]> | null
  /** One venue's readiness for one event, with its shared checks (the details panel). */
  readinessDetail: OperationFor<[readinessId: string]> | null
  /** Event-day coordination: sessions, run of show, exceptions (backend P12.2, not built yet). */
  eventDay: Operation | null
  /** Participating organizations, reviews and their activity (backend P5 participation, P12.3; not built yet). */
  participants: Operation | null
  // Competitions & Events actions and the choices their forms offer.
  createCompetition: Operation | null
  createEvent: OperationFor<[competitionId: string]> | null
  competitionOptions: Operation | null
  venueOptions: Operation | null
  /** The organizer's venue records, and adding one (backend P5.2, D-055 1.4). */
  venueRecords: Operation | null
  createVenueRecord: Operation | null
  /** Reference data the create forms offer: Doc 14's sports, ISO countries with their zones, one country's subdivisions (backend P5.1). */
  sports: Operation | null
  countries: Operation | null
  country: OperationFor<[code: string]> | null
  /** The organizer's events whose local start date is in [from, to] (YYYY-MM-DD). */
  eventsByDate: OperationFor<[from: string, to: string]> | null
  // Fixtures & Schedule actions.
  createFixture: Operation | null
  proposeFixtureChange: OperationFor<[fixtureId: string]> | null
  requestFixtureApproval: OperationFor<[fixtureId: string]> | null
  publishFixtureChange: OperationFor<[fixtureId: string]> | null
  discardFixtureChange: OperationFor<[fixtureId: string]> | null
  // Venues & Readiness actions (venue readiness module, backend P12.1).
  requestReadinessUpdate: OperationFor<[readinessId: string]> | null
  // The organizer accepts a submitted check or sends it back (backend P12.10).
  reviewReadinessCheck: OperationFor<[checkId: string]> | null
  // The organizer sets up an upcoming event venue's checklist, and the choices its form offers (backend P12.12).
  readinessSetupOptions: Operation | null
  setUpReadiness: Operation | null
  // Participating Organizations actions (backend P5.4 and P12.3, not built yet).
  addParticipantOrganization: Operation | null
  inviteParticipant: Operation | null
  /** Reports & Analytics for a query string ("?from=…&to=…&competition=…&region=…"): backend P12.4 with P9, not built yet. */
  reports: OperationFor<[query: string]> | null
  // Reports & Analytics actions (backend P12.4, not built yet).
  createReport: Operation | null
  exportReport: Operation | null
  /** Team & Access: members, invitations, roles as permission groups and open access requests (backend P12.16, P12.3). */
  teamAccess: Operation | null
  // Team & Access actions (backend P12.16, P12.3, D-058).
  inviteTeamMember: Operation | null
  revokeInvitation: OperationFor<[invitationId: string]> | null
  resendInvitation: OperationFor<[invitationId: string]> | null
  changeMemberRole: OperationFor<[memberId: string]> | null
  removeMember: OperationFor<[memberId: string]> | null
  transferOwnership: OperationFor<[memberId: string]> | null
  requestAccess: Operation | null
  approveAccessRequest: OperationFor<[requestId: string]> | null
  declineAccessRequest: OperationFor<[requestId: string]> | null
  cancelAccessRequest: OperationFor<[requestId: string]> | null
  acceptAccessRequest: OperationFor<[requestId: string]> | null
  /** Re-enter the password: privileged grants and ownership transfer need it within 5 minutes. */
  stepUp: Operation | null
  /** The acting organization's activity feed, newest first (backend P4.4; needs `activity.view`). */
  activityFeed: Operation | null
}

export const ORGANIZER_ENDPOINTS: OrganizerEndpoints = {
  overview: null,
  actionCenter: null,
  competitions: null,
  fixtures: null,
  venues: (query) => ({ method: 'GET', path: `/api/v1/organizer/venues/${query}` }),
  readinessDetail: (readinessId) => ({
    method: 'GET',
    path: `/api/v1/venue-readiness/${encodeURIComponent(readinessId)}/`,
  }),
  eventDay: null,
  participants: null,
  createCompetition: { method: 'POST', path: '/api/v1/competitions/' },
  createEvent: (competitionId) => ({
    method: 'POST',
    path: `/api/v1/competitions/${encodeURIComponent(competitionId)}/events/`,
  }),
  // The API's largest page (100): enough for a form's choices at pilot scale.
  competitionOptions: { method: 'GET', path: '/api/v1/competitions/?page_size=100' },
  venueOptions: { method: 'GET', path: '/api/v1/events/venue-options/?page_size=100' },
  venueRecords: { method: 'GET', path: '/api/v1/venue-records/?page_size=100' },
  createVenueRecord: { method: 'POST', path: '/api/v1/venue-records/' },
  sports: { method: 'GET', path: '/api/v1/reference/sports/' },
  countries: { method: 'GET', path: '/api/v1/reference/countries/' },
  country: (code) => ({ method: 'GET', path: `/api/v1/reference/countries/${encodeURIComponent(code)}/` }),
  eventsByDate: (from, to) => ({
    method: 'GET',
    path: `/api/v1/events/?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}&page_size=100`,
  }),
  createFixture: null,
  proposeFixtureChange: null,
  requestFixtureApproval: null,
  publishFixtureChange: null,
  discardFixtureChange: null,
  requestReadinessUpdate: (readinessId) => ({
    method: 'POST',
    path: `/api/v1/venue-readiness/${encodeURIComponent(readinessId)}/update-requests/`,
  }),
  reviewReadinessCheck: (checkId) => ({
    method: 'POST',
    path: `/api/v1/readiness-checks/${encodeURIComponent(checkId)}/review/`,
  }),
  readinessSetupOptions: { method: 'GET', path: '/api/v1/venue-readiness/setup-options/' },
  setUpReadiness: { method: 'POST', path: '/api/v1/venue-readiness/' },
  addParticipantOrganization: null,
  inviteParticipant: null,
  reports: null,
  createReport: null,
  exportReport: null,
  teamAccess: { method: 'GET', path: '/api/v1/organizer/team-access/' },
  inviteTeamMember: { method: 'POST', path: '/api/v1/invitations/' },
  revokeInvitation: (invitationId) => ({ method: 'POST', path: `/api/v1/invitations/${encodeURIComponent(invitationId)}/revoke/` }),
  changeMemberRole: (memberId) => ({ method: 'PATCH', path: `/api/v1/memberships/${encodeURIComponent(memberId)}/` }),
  removeMember: (memberId) => ({ method: 'POST', path: `/api/v1/memberships/${encodeURIComponent(memberId)}/remove/` }),
  resendInvitation: (invitationId) => ({ method: 'POST', path: `/api/v1/invitations/${encodeURIComponent(invitationId)}/resend/` }),
  transferOwnership: (memberId) => ({ method: 'POST', path: `/api/v1/memberships/${encodeURIComponent(memberId)}/transfer-ownership/` }),
  requestAccess: { method: 'POST', path: '/api/v1/access-requests/' },
  approveAccessRequest: (requestId) => ({ method: 'POST', path: `/api/v1/access-requests/${encodeURIComponent(requestId)}/approve/` }),
  declineAccessRequest: (requestId) => ({ method: 'POST', path: `/api/v1/access-requests/${encodeURIComponent(requestId)}/decline/` }),
  cancelAccessRequest: (requestId) => ({ method: 'POST', path: `/api/v1/access-requests/${encodeURIComponent(requestId)}/cancel/` }),
  acceptAccessRequest: (requestId) => ({ method: 'POST', path: `/api/v1/access-requests/${encodeURIComponent(requestId)}/accept/` }),
  stepUp: { method: 'POST', path: '/api/v1/me/step-up/' },
  // Only access entries (invitation, membership, access request and organization events), the API's largest page.
  activityFeed: { method: 'GET', path: '/api/v1/activity/?kind=invitation&kind=membership&kind=access_request&kind=organization&page_size=100' },
}

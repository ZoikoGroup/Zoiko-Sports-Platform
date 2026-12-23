import { newIdempotencyKey } from '../../../api/client'
import { call, type OperationFor } from '../../../api/resource'
import { ORGANIZER_ENDPOINTS as API } from './endpoints'
import {
  toCalendarEvent,
  toReadinessDetail,
  toReadinessSetupOptions,
  toVenuesData,
  venuesQuery,
  type EventResponse,
  type ReadinessDetailResponse,
  type ReadinessSetupOptionsResponse,
  type VenuesResponse,
} from './venuesMapping'
import type {
  AccessActivityItem,
  AccessAsk,
  AccessDecision,
  AccessRequest,
  AccessRequestKind,
  AccessRequestStatus,
  ActionCenterData,
  CalendarEvent,
  CompetitionOption,
  CompetitionsData,
  EventCompetitionOption,
  EventDayData,
  FixtureChangeInput,
  FixturesData,
  NewCompetition,
  NewCompetitionEvent,
  NewFixture,
  NewVenueRecord,
  NewReadinessSetup,
  NewParticipantOrganization,
  NewReport,
  OrganizerOverview,
  ParticipantInvite,
  ParticipantsData,
  PublishInput,
  ReadinessSetupOptions,
  ReferenceCountry,
  ReferenceSport,
  ReferenceSubdivision,
  RegionId,
  ReportExport,
  ReportsData,
  ReportsFilters,
  MemberStatus,
  TeamAccessData,
  TeamActionResult,
  TeamInvite,
  TeamMember,
  TeamRole,
  VenueOption,
  VenueReadiness,
  VenueRecordOption,
  VenuesData,
  VenuesFilters,
} from './types'

/** A cursor page of the API (platform convention: backend/platform_core/pagination.py). */
interface Page<T> {
  next: string | null
  previous: string | null
  results: T[]
}

/**
 * Organizer data access. Screens only talk to this module.
 *
 * Each method runs its operation from endpoints.ts. While an operation is not
 * defined, the call rejects with NotConnectedError: reads render their "not
 * connected" state, actions show that they are not available. Responses are
 * expected in the view-model shapes of types.ts; if the agreed API differs,
 * map the response here so that no component changes.
 *
 * Actions resolve when the server has accepted them; screens then refresh
 * their data from the server instead of predicting the result locally.
 */
/** Pages of 100 the events list follows: 500 events, far beyond the pilot's scale. */
const MAX_EVENT_PAGES = 5

const at = <Args extends unknown[]>(operation: OperationFor<Args> | null, ...args: Args) => (operation ? operation(...args) : null)

export const organizerApi = {
  overview: (signal?: AbortSignal) => call<OrganizerOverview>(API.overview, undefined, { signal }),
  actionCenter: (signal?: AbortSignal) => call<ActionCenterData>(API.actionCenter, undefined, { signal }),
  competitions: (signal?: AbortSignal) => call<CompetitionsData>(API.competitions, undefined, { signal }),
  fixtures: (signal?: AbortSignal) => call<FixturesData>(API.fixtures, undefined, { signal }),
  /** Venues & Readiness for one choice of filters (totals follow them, backend P12.13). */
  venues: (filters: VenuesFilters = {}, signal?: AbortSignal): Promise<VenuesData> =>
    call<VenuesResponse>(at(API.venues, venuesQuery(filters)), undefined, { signal }).then(toVenuesData),
  /** One venue's readiness for one event with its checks: the details panel (backend P12.13). */
  readinessDetail: (readinessId: string, signal?: AbortSignal): Promise<VenueReadiness> =>
    call<ReadinessDetailResponse>(at(API.readinessDetail, readinessId), undefined, { signal }).then(toReadinessDetail),
  /**
   * The organizer's events whose local start date is in [from, to] (YYYY-MM-DD, at most 92 days;
   * GET /api/v1/events/, backend P5.8), soonest first. Follows the cursor pages, at most
   * MAX_EVENT_PAGES of 100.
   */
  eventsByDate: async (from: string, to: string, signal?: AbortSignal): Promise<CalendarEvent[]> => {
    const first = at(API.eventsByDate, from, to)
    if (!first) return call<never>(null)
    const events: CalendarEvent[] = []
    let cursor: string | null = null
    for (let page = 0; page < MAX_EVENT_PAGES; page++) {
      const operation = cursor ? { ...first, path: `${first.path}&cursor=${encodeURIComponent(cursor)}` } : first
      const response: Page<EventResponse> = await call<Page<EventResponse>>(operation, undefined, { signal })
      events.push(...response.results.map(toCalendarEvent))
      cursor = response.next ? new URL(response.next, window.location.origin).searchParams.get('cursor') : null
      if (!cursor) break
    }
    return events
  },
  eventDay: (signal?: AbortSignal) => call<EventDayData>(API.eventDay, undefined, { signal }),
  participants: (signal?: AbortSignal) => call<ParticipantsData>(API.participants, undefined, { signal }),

  /**
   * POST /api/v1/competitions/ (backend P5.6, P5.2): name, sport key, country, IANA zone and the
   * optional subdivision, season label, description and local dates. It is created as a Draft.
   * One Idempotency-Key per submission.
   */
  createCompetition: (input: NewCompetition) =>
    call<unknown>(
      API.createCompetition,
      {
        name: input.name.trim(),
        sport: input.sport,
        country: input.country,
        subdivision: input.subdivision,
        time_zone: input.timeZone,
        season_label: input.seasonLabel.trim(),
        description: input.description.trim(),
        start_date: input.startDate || null,
        end_date: input.endDate || null,
      },
      { headers: { 'Idempotency-Key': newIdempotencyKey() } },
    ),
  /**
   * POST /api/v1/competitions/{id}/events/ (backend P5.6): at a venue organization (`venue_id`) or at
   * one of the organizer's venue records (`venue_record_id`, P5.2); the country is a reference code
   * and the server derives the region from it (P5.1); the start is a UTC instant with its zone.
   * One Idempotency-Key per submission.
   */
  createEvent: (input: NewCompetitionEvent) =>
    call<unknown>(
      at(API.createEvent, input.competitionId),
      {
        name: input.name.trim(),
        ...(input.venue.kind === 'organization' ? { venue_id: input.venue.id } : { venue_record_id: input.venue.id }),
        city: input.city.trim(),
        country: input.country,
        time_zone: input.timeZone,
        starts_at: input.startsAt,
      },
      { headers: { 'Idempotency-Key': newIdempotencyKey() } },
    ),
  /** The competitions the Create Event form offers (GET /api/v1/competitions/, backend P5.6). */
  competitionOptions: (signal?: AbortSignal): Promise<CompetitionOption[]> =>
    call<Page<{ id: string; name: string }>>(API.competitionOptions, undefined, { signal }).then((page) =>
      page.results.map(({ id, name }) => ({ id, name })),
    ),
  /** The competitions that still take events: Draft or Active (GET /api/v1/competitions/, backend P5.2). */
  eventCompetitionOptions: (signal?: AbortSignal): Promise<EventCompetitionOption[]> =>
    call<Page<{ id: string; name: string; status: string; time_zone: string; start_date: string | null; end_date: string | null }>>(
      API.competitionOptions,
      undefined,
      { signal },
    ).then((page) =>
      page.results
        .filter((c) => c.status === 'draft' || c.status === 'active')
        .map((c) => ({ id: c.id, name: c.name, timeZone: c.time_zone, startDate: c.start_date, endDate: c.end_date })),
    ),
  /** The organizer's venue records, by name (GET /api/v1/venue-records/, backend P5.2). */
  venueRecords: (signal?: AbortSignal): Promise<VenueRecordOption[]> =>
    call<Page<VenueRecordOption>>(API.venueRecords, undefined, { signal }).then((page) =>
      page.results.map(({ id, name, city, country }) => ({ id, name, city, country })),
    ),
  /** Records a venue that is not on the platform yet (POST /api/v1/venue-records/, backend P5.2). One key per submission. */
  createVenueRecord: (input: NewVenueRecord): Promise<VenueRecordOption> =>
    call<VenueRecordOption>(
      API.createVenueRecord,
      { name: input.name.trim(), city: input.city.trim(), country: input.country, time_zone: input.timeZone },
      { headers: { 'Idempotency-Key': newIdempotencyKey() } },
    ).then(({ id, name, city, country }) => ({ id, name, city, country })),
  /** The venues an event can be scheduled at (GET /api/v1/events/venue-options/, backend P5.8). */
  venueOptions: (signal?: AbortSignal): Promise<VenueOption[]> =>
    call<Page<VenueOption>>(API.venueOptions, undefined, { signal }).then((page) =>
      page.results.map(({ id, name, country }) => ({ id, name, country })),
    ),
  /** Doc 14's sports by label (GET /api/v1/reference/sports/, backend P5.1). */
  sports: (signal?: AbortSignal): Promise<ReferenceSport[]> =>
    call<{ results: { key: string; label: string; enabled: boolean }[] }>(API.sports, undefined, { signal }).then((body) =>
      body.results.map(({ key, label, enabled }) => ({ key, label, enabled })),
    ),
  /** ISO countries by name with their workspace region and IANA zones (GET /api/v1/reference/countries/, P5.1). */
  countries: (signal?: AbortSignal): Promise<ReferenceCountry[]> =>
    call<{ results: { code: string; name: string; operating_region: string | null; time_zones: string[]; enabled: boolean }[] }>(
      API.countries,
      undefined,
      { signal },
    ).then((body) =>
      body.results.map((c) => ({
        code: c.code,
        name: c.name,
        region: c.operating_region ? (c.operating_region.replace(/_/g, '-') as RegionId) : null,
        timeZones: c.time_zones,
        enabled: c.enabled,
      })),
    ),
  /** One country's ISO 3166-2 subdivisions ([] where none are imported; GET /api/v1/reference/countries/{code}/, P5.1). */
  subdivisions: (code: string, signal?: AbortSignal): Promise<ReferenceSubdivision[]> =>
    call<{ subdivisions: { code: string; name: string }[] }>(at(API.country, code), undefined, { signal }).then((body) =>
      body.subdivisions.map(({ code, name }) => ({ code, name })),
    ),

  createFixture: (input: NewFixture) => call<unknown>(API.createFixture, input),
  proposeFixtureChange: (fixtureId: string, input: FixtureChangeInput) =>
    call<unknown>(at(API.proposeFixtureChange, fixtureId), input),
  requestFixtureApproval: (fixtureId: string, version: number) =>
    call<unknown>(at(API.requestFixtureApproval, fixtureId), { version }),
  publishFixtureChange: (fixtureId: string, input: PublishInput) => call<unknown>(at(API.publishFixtureChange, fixtureId), input),
  discardFixtureChange: (fixtureId: string) => call<unknown>(at(API.discardFixtureChange, fixtureId)),

  /** Asks the venue to update its readiness (it appears in the venue's activity feed). One key per submission. */
  requestReadinessUpdate: (readinessId: string, message: string) =>
    call<unknown>(at(API.requestReadinessUpdate, readinessId), { message }, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),
  /** Accepts a venue's submitted check, or sends it back with a reason (the venue's feed shows it). One key per submission. */
  reviewReadinessCheck: (checkId: string, review: { accepted: boolean; note?: string }) =>
    call<unknown>(at(API.reviewReadinessCheck, checkId), { accepted: review.accepted, note: review.note ?? '' }, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),
  /** The events a venue checklist can be set up for, and the suggested checks (backend P12.12). */
  readinessSetupOptions: (signal?: AbortSignal): Promise<ReadinessSetupOptions> =>
    call<ReadinessSetupOptionsResponse>(API.readinessSetupOptions, undefined, { signal }).then(toReadinessSetupOptions),
  /**
   * Gives an upcoming event's venue its checklist (backend P12.12); resolves with the readiness,
   * or the existing one if the venue already had a checklist for that event. One key per submission.
   */
  setUpReadiness: (input: NewReadinessSetup): Promise<VenueReadiness> =>
    call<ReadinessDetailResponse>(
      API.setUpReadiness,
      {
        event_id: input.eventId,
        checks: input.checks.map(({ title, critical }) => ({ title: title.trim(), critical })),
        due_at: input.dueAt,
      },
      { headers: { 'Idempotency-Key': newIdempotencyKey() } },
    ).then(toReadinessDetail),

  /** Adds an organization reference to the organizer's directory. One key per submission. */
  addParticipantOrganization: (input: NewParticipantOrganization) =>
    call<unknown>(API.addParticipantOrganization, input, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),
  /** Invites an organization to take part in a competition. One key per submission. */
  inviteParticipant: (input: ParticipantInvite) =>
    call<unknown>(API.inviteParticipant, input, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),

  /** Reports & Analytics for one choice of filters (backend P12.4 with P9). */
  reports: (filters: ReportsFilters, signal?: AbortSignal) =>
    call<ReportsData>(at(API.reports, reportsQuery(filters)), undefined, { signal }),
  /** Saves the current filters as a named report. One key per submission. */
  createReport: (input: NewReport) =>
    call<unknown>(API.createReport, input, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),
  /** Starts an export of the current view or a saved report. One key per submission. */
  exportReport: (input: ReportExport) =>
    call<unknown>(API.exportReport, input, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),

  /** GET /api/v1/organizer/team-access/ (backend P12.16, P12.3), mapped to the page's view model. */
  teamAccess: (signal?: AbortSignal) => call<TeamAccessResponse>(API.teamAccess, undefined, { signal }).then(toTeamAccessData),
  /**
   * Invites one person with one or more roles to the whole organization (POST /api/v1/invitations/).
   * A privileged role from an owner answers 202 with an access request for a second owner (D-058).
   * One key per submission.
   */
  inviteTeamMember: (input: TeamInvite) =>
    call<unknown>(
      API.inviteTeamMember,
      { email: input.email, roles: input.roles, name: input.name ?? '', message: input.message ?? '' },
      { headers: { 'Idempotency-Key': newIdempotencyKey() } },
    ).then(toActionResult),
  /**
   * Gives a member exactly these roles, primary first, based on the version the page read (409 if
   * it changed since). Like an invitation, a privileged role may wait for approval. One key per submission.
   */
  changeMemberRoles: (member: TeamMember, roles: string[]) =>
    call<unknown>(at(API.changeMemberRole, member.id), { roles, version: member.version }, { headers: { 'Idempotency-Key': newIdempotencyKey() } }).then(
      toActionResult,
    ),
  /** Ends a member's access at once, or withdraws an invitation. One key per submission. */
  removeMember: (member: TeamMember) =>
    member.status === 'invited'
      ? call<unknown>(at(API.revokeInvitation, member.id), undefined, { headers: { 'Idempotency-Key': newIdempotencyKey() } })
      : call<unknown>(at(API.removeMember, member.id), { version: member.version }, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),
  /** Emails a new link with a full 72 hours; the earlier link stops working. One key per submission. */
  resendInvitation: (member: TeamMember) =>
    call<unknown>(at(API.resendInvitation, member.id), undefined, { headers: { 'Idempotency-Key': newIdempotencyKey() } }),
  /** An owner nominates a member to own the organization in their place (needs step-up). One key per submission. */
  transferOwnership: (member: TeamMember) =>
    call<AccessRequestResponse>(at(API.transferOwnership, member.id), undefined, { headers: { 'Idempotency-Key': newIdempotencyKey() } }).then(toAccessRequest),
  /** The signed-in member asks for roles in the organization they act in. One key per submission. */
  requestAccess: (input: AccessAsk) =>
    call<AccessRequestResponse>(API.requestAccess, { roles: input.roles, reason: input.reason ?? '' }, { headers: { 'Idempotency-Key': newIdempotencyKey() } }).then(
      toAccessRequest,
    ),
  /** Approves or declines an access request. An approved request that no longer applies comes back canceled. One key per submission. */
  decideAccessRequest: (requestId: string, decision: AccessDecision) =>
    call<AccessRequestResponse>(
      at(decision.approve ? API.approveAccessRequest : API.declineAccessRequest, requestId),
      { note: decision.note ?? '' },
      { headers: { 'Idempotency-Key': newIdempotencyKey() } },
    ).then(toAccessRequest),
  /** The requester withdraws their request. One key per submission. */
  cancelAccessRequest: (requestId: string) =>
    call<AccessRequestResponse>(at(API.cancelAccessRequest, requestId), undefined, { headers: { 'Idempotency-Key': newIdempotencyKey() } }).then(toAccessRequest),
  /** The ownership nominee accepts; a second owner (or Zoiko) then approves. One key per submission. */
  acceptAccessRequest: (requestId: string) =>
    call<AccessRequestResponse>(at(API.acceptAccessRequest, requestId), undefined, { headers: { 'Idempotency-Key': newIdempotencyKey() } }).then(toAccessRequest),
  /** Re-enters the password; privileged grants are allowed for the next 5 minutes (400 invalid_password). */
  stepUp: (password: string) => call<unknown>(API.stepUp, { password }),
  /**
   * The organization's invitation, membership, access request and organization entries from its activity feed,
   * newest first (GET /api/v1/activity/?kind=…, backend P4.4; the server filters by kind, P4.6).
   */
  accessActivity: (signal?: AbortSignal): Promise<AccessActivityItem[]> =>
    call<Page<{ id: string; occurred_at: string; kind: string; summary: string }>>(API.activityFeed, undefined, { signal }).then((page) =>
      page.results.map((e) => ({ id: e.id, at: e.occurred_at, kind: e.kind, summary: e.summary })),
    ),
}

/** "?from=2026-11-01&to=2026-12-14&competition=…&region=north_america" (API region codes use underscores). */
export function reportsQuery({ competition, region, from, to }: ReportsFilters): string {
  const query = new URLSearchParams({ from, to })
  if (competition) query.set('competition', competition)
  if (region !== 'all') query.set('region', region.replace(/-/g, '_'))
  return `?${query}`
}

/** The Team & Access screen endpoint's answer (backend workspaces/organizer/team_access.py). */
interface TeamAccessResponse {
  generated_at: string
  summary: { members: number; pending_invitations: number; reviews_due: number | null; groups: number }
  members: {
    id: string
    name: string
    email: string
    role: TeamRole
    roles?: TeamRole[]
    status: MemberStatus
    expires_at: string | null
    version: number | null
    is_you: boolean
    manageable: boolean
  }[]
  groups: { id: string; name: string; description: string; members: number }[]
  requests?: AccessRequestResponse[]
  assignable_roles: TeamRole[]
}

/** An access request as the API gives it (backend organizations/api/serializers.py). */
interface AccessRequestResponse {
  id: string
  kind: 'role_change' | 'invitation' | 'access_request' | 'ownership_transfer'
  status: 'awaiting_nominee' | 'pending' | 'approved' | 'declined' | 'canceled' | 'expired'
  person: string
  email: string
  roles: TeamRole[]
  requested_by: string
  reason: string
  decision_note?: string
  created_at: string
  expires_at: string
  awaits_security: boolean
  can_decide: boolean
  can_accept: boolean
  can_cancel: boolean
}

function toAccessRequest(r: AccessRequestResponse): AccessRequest {
  return {
    id: r.id,
    kind: r.kind.replace(/_/g, '-') as AccessRequestKind,
    status: r.status.replace(/_/g, '-') as AccessRequestStatus,
    person: r.person,
    email: r.email,
    roles: r.roles,
    requestedBy: r.requested_by,
    reason: r.reason,
    decisionNote: r.decision_note ?? '',
    createdAt: r.created_at,
    dueAt: r.expires_at,
    awaitsSecurity: r.awaits_security,
    canDecide: r.can_decide,
    canAccept: r.can_accept,
    canCancel: r.can_cancel,
  }
}

/** 202 answers carry an access request (it has `requested_by`); 200/201 answers the changed member or invitation. */
function toActionResult(body: unknown): TeamActionResult {
  return body && typeof body === 'object' && 'requested_by' in body
    ? { awaitingApproval: true, request: toAccessRequest(body as AccessRequestResponse) }
    : { awaitingApproval: false }
}

/**
 * Roles are the permission groups; grants cover the whole organization for now (scoped grants:
 * P12.17), so regions and competitions are empty ("all").
 */
function toTeamAccessData(response: TeamAccessResponse): TeamAccessData {
  return {
    generatedAt: response.generated_at,
    summary: {
      members: response.summary.members,
      pendingInvitations: response.summary.pending_invitations,
      reviewsDue: response.summary.reviews_due,
      groups: response.summary.groups,
    },
    members: response.members.map((m) => ({
      id: m.id,
      name: m.name,
      email: m.email,
      title: null,
      role: m.role,
      roles: m.roles?.length ? m.roles : [m.role],
      group: { id: m.role.code, name: m.role.name },
      regions: [],
      competitions: [],
      status: m.status,
      expiresAt: m.expires_at,
      version: m.version,
      manageable: m.manageable,
      isYou: m.is_you,
    })),
    requests: (response.requests ?? []).map(toAccessRequest),
    groups: response.groups,
    assignableRoles: response.assignable_roles,
  }
}

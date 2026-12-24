/**
 * View models for the Organizer workspace: exactly what each screen renders.
 *
 * These describe the UI's needs, not the backend's wire format. When the API
 * contract is agreed, organizerApi.ts maps its responses onto these shapes, so
 * components do not change. All instants are ISO-8601 strings in UTC; anything
 * placed in time carries its own IANA zone.
 *
 * `null` (or an absent key) means "not known", which the UI shows as "—" or an
 * explanatory empty state. It never means zero.
 */

export type SportId = 'football' | 'basketball' | 'cricket' | 'tennis' | 'soccer' | 'baseball' | 'ice-hockey'

export type RegionId = 'north-america' | 'south-america' | 'europe' | 'africa' | 'asia' | 'oceania'

export type EventStatus = 'confirmed' | 'scheduled' | 'preparing' | 'ready' | 'in-progress'

/* ----------------------------------------------------------------- Overview */

/** The four headline figures of the Overview design (labels and icons live in the UI). */
export type KpiId = 'active-competitions' | 'total-events' | 'participating-organizations' | 'countries-regions'

export interface KpiValue {
  value: number
  /** Percentage change against the previous period; omitted when not meaningful. */
  changePercent?: number
}

export interface UpcomingEvent {
  id: string
  name: string
  sport: SportId
  region: RegionId
  city: string
  country: string
  startsAt: string
  endsAt: string
  timeZone: string
  status: EventStatus
}

/** Competitions run per calendar month (oldest first, `month` as YYYY-MM). */
export interface ActivityPoint {
  month: string
  competitions: number
}

export interface CompetitionActivity {
  /** Up to the last 12 months, oldest first. */
  months: ActivityPoint[]
  /** Change against the equal period before, by window length in months. */
  changePercent: Partial<Record<6 | 12, number>>
}

export interface Participation {
  registeredTeams: number | null
  countries: number | null
  /** Regions with active participants, marked on the map. */
  regions: RegionId[]
}

export interface OperationalAlert {
  id: string
  severity: 'critical' | 'warning'
  title: string
  createdAt: string
}

export interface ApprovalTask {
  id: string
  label: string
  pending: number
  /** Organizer module that handles it (route segment). */
  module: string
}

export interface RecentUpdate {
  id: string
  summary: string
  subject: string
  at: string
}

export interface Notification {
  id: string
  title: string
  detail: string
  createdAt: string
  unread: boolean
}

export interface OrganizerOverview {
  generatedAt: string
  kpis: Partial<Record<KpiId, KpiValue>>
  upcomingEvents: UpcomingEvent[]
  activity: CompetitionActivity | null
  participation: Participation | null
  alerts: OperationalAlert[]
  tasks: { totalPending: number | null; items: ApprovalTask[] }
  recentUpdates: RecentUpdate[]
  /** Open items for the sidebar badge; null hides the badge. */
  actionCenter: { open: number | null }
  notifications: Notification[]
}

/* ------------------------------------------------------------ Action Center */

export type ActionPriority = 'high' | 'medium' | 'low'

/** What an action is about; picks its icon. */
export type ActionKind = 'schedule' | 'registration' | 'review' | 'document' | 'venue'

export interface ActionItem {
  id: string
  title: string
  /** Event (and place) it concerns. */
  context: string
  kind: ActionKind
  priority: ActionPriority
  dueAt: string
  /** Organizer module that handles it (route segment). */
  module: string
}

export type ApprovalKind = 'registration' | 'venue' | 'fixture' | 'document' | 'sponsorship' | 'media' | 'officials'

export interface ApprovalGroup {
  id: string
  kind: ApprovalKind
  title: string
  /** "8 organizations", "3 venues"… */
  scope: string
  pending: number
  module: string
}

export interface Deadline {
  id: string
  title: string
  dueAt: string
  module: string
}

/** Totals across everything, not only the rows sent. */
export interface ActionSummary {
  actions: number
  approvals: number
  deadlines: number
  alerts: number
}

export interface ActionCenterData {
  generatedAt: string
  summary: ActionSummary | null
  /** Highest priority first, then soonest due. */
  queue: ActionItem[]
  approvals: ApprovalGroup[]
  alerts: OperationalAlert[]
  deadlines: Deadline[]
}

/* --------------------------------------------------- Competitions & Events */

export type CountryCode = 'US' | 'CA' | 'AR' | 'ES' | 'NG' | 'JP' | 'IN' | 'AU'

/** Competition lifecycle, in order (pending confirmation of the agreed lifecycle). */
export type CompetitionStatus = 'draft' | 'scheduled' | 'preparing' | 'active' | 'completed'

export type CompetitionEventStatus = 'confirmed' | 'planning' | 'draft'

export interface CompetitionEvent {
  id: string
  name: string
  venue: string
  startsAt: string
  status: CompetitionEventStatus
}

export interface HistoryEntry {
  id: string
  at: string
  actor: string
  summary: string
}

export interface Competition {
  id: string
  name: string
  sport: SportId
  country: CountryCode
  region: RegionId
  city: string
  timeZone: string
  startsAt: string
  endsAt: string
  status: CompetitionStatus
  /** Organizations taking part. */
  organizations: number
  events: CompetitionEvent[]
  history: HistoryEntry[]
}

export interface AttentionItem {
  id: string
  kind: 'schedule' | 'venue' | 'participation'
  /** Items waiting in this group. */
  count: number
  title: string
  detail: string
  cta: string
  module: string
}

export interface CompetitionsData {
  generatedAt: string
  /** Organization-wide count; the directory lists the competitions you manage. */
  activeCompetitions: number | null
  competitions: Competition[]
  attention: AttentionItem[]
  updates: RecentUpdate[]
}

/**
 * What the Create Competition form collects (POST /api/v1/competitions/, backend P5.2, D-055 2.5).
 * Optional text is '' when not given; dates are local calendar days (YYYY-MM-DD) or '' (optional in Draft).
 */
export interface NewCompetition {
  name: string
  /** A sport key of the reference catalogue (GET /api/v1/reference/sports/), e.g. SOCCER. */
  sport: string
  /** ISO 3166-1 alpha-2 code from the reference data. */
  country: string
  /** ISO 3166-2 code of the country, e.g. US-CA, or ''. */
  subdivision: string
  /** The competition's IANA time zone: its dates are days in this zone. */
  timeZone: string
  seasonLabel: string
  description: string
  startDate: string
  endDate: string
}

/** Where an event takes place: a venue organization on the platform, or one of the organizer's venue records. */
export type EventVenue = { kind: 'organization'; id: string } | { kind: 'record'; id: string }

/** What the Create Event form collects. */
/** An event to schedule (POST /api/v1/competitions/{id}/events/, backend P5.6). */
export interface NewCompetitionEvent {
  competitionId: string
  /** For the confirmation message only; not sent. */
  competitionName: string
  name: string
  /** A venue organization from the venue options, or one of the organizer's venue records (backend P5.2). */
  venue: EventVenue
  city: string
  /** ISO 3166-1 alpha-2 code from the reference data; the server derives the event's region from it. */
  country: string
  /** IANA time zone the date and time were entered in. */
  timeZone: string
  /** The start as an instant in UTC (RFC 3339), computed from the local date, time and zone. */
  startsAt: string
}

/** A sport the create forms offer (GET /api/v1/reference/sports/, backend P5.1). */
export interface ReferenceSport {
  /** Stable key, e.g. SOCCER. */
  key: string
  label: string
  /** A pilot sport a competition may be activated with (D-055: Basketball, Soccer). */
  enabled: boolean
}

/** A country the create forms offer (GET /api/v1/reference/countries/, backend P5.1). */
export interface ReferenceCountry {
  /** ISO 3166-1 alpha-2, e.g. US. */
  code: string
  name: string
  /** The workspace region derived from UN M49; null where M49 gives none (events can't be scheduled there). */
  region: RegionId | null
  /** IANA zones listed for the country, in IANA's order (a selection aid, never the zone itself). */
  timeZones: string[]
  /** A live-creation market (D-055: the United States). */
  enabled: boolean
}

/** A competition the organizer can add events to (GET /api/v1/competitions/, backend P5.6/P5.8). */
export interface CompetitionOption {
  id: string
  name: string
}

/** A competition that still takes events: Draft or Active (backend P5.2). Dates are local days or null. */
export interface EventCompetitionOption {
  id: string
  name: string
  timeZone: string
  startDate: string | null
  endDate: string | null
}

/** A venue not on the platform yet that the organizer keeps a record of (GET /api/v1/venue-records/, backend P5.2). */
export interface VenueRecordOption {
  id: string
  name: string
  city: string
  country: string
}

/** A venue record to add (POST /api/v1/venue-records/, backend P5.2). */
export interface NewVenueRecord {
  name: string
  city: string
  country: string
  timeZone: string
}

/** An ISO 3166-2 subdivision of a country (GET /api/v1/reference/countries/{code}/, backend P5.1). */
export interface ReferenceSubdivision {
  code: string
  name: string
}

/** A venue an event can be scheduled at (GET /api/v1/events/venue-options/, backend P5.8). */
export interface VenueOption {
  id: string
  name: string
  /** ISO 3166-1 alpha-2, when the venue registered one. */
  country: string | null
}

/* ------------------------------------------------------ Fixtures & Schedule */

/** One published version of a fixture's time and place. */
export interface FixtureRevision {
  version: number
  startsAt: string
  venue: string
  reason: string
  author: string
  publishedAt: string
}

/**
 * A proposed change that is not yet published. "proposed" is a draft; once
 * approval is requested it is "awaiting-approval" until published or discarded.
 */
export interface FixtureChange {
  /** The version this change will become. */
  version: number
  /** The published version it was proposed against (publication fails if that moved). */
  baseVersion: number
  startsAt: string
  venue: string
  reason: string
  author: string
  proposedAt: string
  state: 'proposed' | 'awaiting-approval'
}

export interface FixtureRecipient {
  role: 'Home club' | 'Away club' | 'Venue' | 'Officials'
  name: string
}

/**
 * What the signed-in user may do with a fixture right now. Decided by the
 * server from their role and event authority; the UI only shows what is allowed.
 */
export type FixtureAction = 'propose' | 'request-approval' | 'approve' | 'discard'

export interface Fixture {
  id: string
  competitionId: string
  competition: string
  sport: SportId
  home: string
  away: string
  city: string
  country: CountryCode
  region: RegionId
  timeZone: string
  /** Published versions, newest first; empty for a fixture never published. */
  revisions: FixtureRevision[]
  change?: FixtureChange
  /** A scheduling conflict raised against this fixture. */
  conflict?: string
  /** Marked as a key match on the calendar. */
  key?: boolean
  recipients: FixtureRecipient[]
  allowedActions: FixtureAction[]
}

export interface ScheduleConflict {
  id: string
  fixtureId: string
  kind: 'venue' | 'officials'
  title: string
  detail: string
}

export interface FixtureSummary {
  total: number
  confirmed: number
  pendingReview: number
  conflicts: number
}

export interface FixturesData {
  generatedAt: string
  /** Organization-wide totals; the list shows your upcoming fixtures. */
  summary: FixtureSummary | null
  fixtures: Fixture[]
  conflicts: ScheduleConflict[]
  /** Days (YYYY-MM-DD) when a competition event starts, for the calendar. */
  eventDays: string[]
}

/** What the Create Fixture form collects. */
export interface NewFixture {
  competitionId: string
  home: string
  away: string
  /** UTC instant of the local date and time entered, in the competition's zone. */
  startsAt: string
}

/** A proposed new time and/or venue for a published fixture. */
export interface FixtureChangeInput {
  /** The published version the change is proposed against. */
  baseVersion: number
  startsAt: string
  venue: string
  reason: string
}

/** Approval and publication of a change awaiting approval. */
export interface PublishInput {
  /** The published version the approver reviewed; publication must fail if it moved. */
  expectedVersion: number
  reason: string
}

/* ------------------------------------------------------- Venues & Readiness */

/**
 * A venue's readiness for one event, as the organizer sees it. Readiness checks,
 * evidence and their review come from the venue readiness module (backend P12.1);
 * the check states inside are the server's wording, pending the agreed list (K5).
 */
export type ReadinessStatus = 'ready' | 'pending-review' | 'needs-attention'

export interface ReadinessCheck {
  id: string
  title: string
  /** complete: accepted; pending: submitted or in progress; attention: blocked, reopened or overdue. */
  state: 'complete' | 'pending' | 'attention'
  /** The server's label for the state ("Submitted", "Reopened", …). */
  label: string
}

export interface VenueReadiness {
  /** The readiness record (one venue for one event). */
  id: string
  venueId: string
  venue: string
  /** The event this readiness is for (the Event-Day page selects events by it). */
  eventId: string
  event: string
  competitionId: string
  competition: string
  city: string
  /** ISO 3166-1 alpha-2 country code. */
  country: string
  region: RegionId
  /** The event's IANA time zone; local times are shown in it. */
  timeZone: string
  startsAt: string
  status: ReadinessStatus
  /** Evidence items the venue has shared for this event. */
  evidenceItems: number
  /** Completed and total readiness checks, when the venue has a checklist. */
  checks: { complete: number; total: number } | null
  /** Why it needs attention (status needs-attention). */
  issue?: string
  /**
   * The shared checks, in checklist order. Only the details read (GET /api/v1/venue-readiness/{id}/)
   * carries them; queue rows have the counts in `checks` (backend P12.13).
   */
  checkList?: ReadinessCheck[]
}

/** An event of the organizer's competitions (GET /api/v1/events/, backend P5.8). */
export interface CalendarEvent {
  id: string
  competitionId: string
  competition: string
  name: string
  venueId: string
  venue: string
  city: string
  /** ISO 3166-1 alpha-2 country code. */
  country: string
  region: RegionId
  /** The event's IANA time zone. */
  timeZone: string
  startsAt: string
  /** Backend EventStatus (D-055 1.3). */
  status: 'draft' | 'scheduled' | 'in_progress' | 'completed' | 'abandoned' | 'canceled'
}

/**
 * One event on the Event-Day page: the event itself, and its venue readiness when the venue has
 * a checklist for it (null otherwise).
 */
export interface EventDayRow {
  eventId: string
  event: string
  competitionId: string
  competition: string
  venueId: string
  venue: string
  city: string
  country: string
  region: RegionId
  timeZone: string
  startsAt: string
  readiness: VenueReadiness | null
}

/** The four summary figures: organization totals from the server. */
export interface VenueSummary {
  totalVenues: number
  ready: number
  pendingReview: number
  needsAttention: number
}

export interface VenueAttentionItem {
  id: string
  /** The readiness record it concerns (opens its details). */
  readinessId: string | null
  venue: string
  detail: string
  severity: 'high' | 'medium' | 'low'
}

export interface VenueActivityItem {
  id: string
  readinessId: string | null
  venue: string
  /** "Readiness check completed", "Evidence review in progress", … */
  summary: string
  kind: 'completed' | 'in-progress' | 'scheduled'
  at: string
  /** The venue's time zone (the time is shown as the venue sees it). */
  timeZone: string
}

export interface RegionalReadiness {
  region: RegionId
  ready: number
  total: number
}

/**
 * The Venues & Readiness page for one choice of filters (backend P12.13). Competition and region
 * narrow the summary, queue, attention and activity alike; regions follow the competition only;
 * status narrows the queue only, so the tab counts stay visible.
 */
export interface VenuesData {
  generatedAt: string
  summary: VenueSummary | null
  /** Soonest event first, at most the requested limit. */
  venues: VenueReadiness[]
  /** Queue rows matching the filters, before the limit. */
  venuesTotal: number
  attention: VenueAttentionItem[]
  /** Today's readiness activity across venues. */
  activity: VenueActivityItem[]
  regions: RegionalReadiness[]
  /** Every competition in the queue, by name: the Competition filter's options. */
  competitions: { id: string; name: string }[]
}

/** What the Venues & Readiness read is asked for; anything left out is not filtered. */
export interface VenuesFilters {
  competition?: string | null
  region?: RegionId | 'all'
  status?: ReadinessStatus | null
  /** The most queue rows (server default 50, at most 200). */
  limit?: number
}

/** An upcoming event whose venue has no readiness checklist yet (backend P12.12). */
export interface ReadinessSetupEvent {
  id: string
  name: string
  competitionId: string
  competition: string
  venueId: string
  venue: string
  city: string
  region: RegionId
  /** The event's IANA time zone. */
  timeZone: string
  startsAt: string
}

/** One checklist item: a suggested one, or one the organizer adds. */
export interface ReadinessSetupCheck {
  title: string
  /** Safety-critical: its problems are high severity. */
  critical: boolean
}

/** What the Set Up Readiness form offers (GET /api/v1/venue-readiness/setup-options/). */
export interface ReadinessSetupOptions {
  /** Soonest first, at most 200. */
  events: ReadinessSetupEvent[]
  /** All such events, including any beyond the first 200. */
  eventsTotal: number
  /** The suggested checklist (decision D-049, until templates are decided). */
  suggestedChecks: ReadinessSetupCheck[]
}

/** A venue checklist to set up (POST /api/v1/venue-readiness/). Every check is shared with the organizer. */
export interface NewReadinessSetup {
  eventId: string
  checks: ReadinessSetupCheck[]
  /** When every check is due (UTC instant), or null. */
  dueAt: string | null
}

/* --------------------------------------------------- Event-Day Coordination */

/**
 * Event-day coordination (backend P12.2, Doc 07). Not built yet: these shapes follow the
 * document's proposal and are confirmed when the backend delivers the endpoint. Events,
 * start times, venues and readiness come from the venue readiness module meanwhile.
 */
export type MilestoneState = 'pending' | 'in-progress' | 'done' | 'skipped'

/** One run-of-show milestone (Doc 07 WF-07B). A milestone linked to a fixture is read-only here. */
export interface RunOfShowItem {
  id: string
  eventId: string
  title: string
  /** Responsible role or organization, as the server names it. */
  owner: string
  plannedAt: string
  timeZone: string
  state: MilestoneState
}

export type ExceptionSeverity = 'critical' | 'high' | 'normal'
export type ExceptionStatus = 'open' | 'in-review' | 'action-pending' | 'resolved'

/** An operational exception logged on event day (Doc 07 WF-07C/D). */
export interface EventException {
  id: string
  eventId: string
  summary: string
  severity: ExceptionSeverity
  status: ExceptionStatus
  owner: string | null
  reportedAt: string
  reviewDueAt: string | null
}

/** One coordination session per event (Doc 07 §05). */
export interface CoordinationSession {
  eventId: string
  state: 'planned' | 'active' | 'closed'
  /** Every due milestone done on time; null when the session has no milestones yet. */
  onSchedule: boolean | null
}

export interface EventDayData {
  generatedAt: string
  sessions: CoordinationSession[]
  runOfShow: RunOfShowItem[]
  exceptions: EventException[]
}

/* ---------------------------------------------- Participating Organizations */

/**
 * Organizations taking part in the organizer's competitions (Doc 01 venue and team
 * references, Doc 08 event sharing, Doc 10 clubs). Participation is backend P5.2/P5.4 and
 * P12.3, not built yet: these shapes are confirmed when it is. Until then the page lists the
 * venue organizations that host the organizer's events (venue readiness, backend P12.1).
 */
export type OrganizationType = 'club' | 'venue' | 'federation' | 'partner'
export type ParticipationStatus = 'confirmed' | 'pending-review' | 'needs-attention'

export interface ParticipantOrganization {
  id: string
  name: string
  type: OrganizationType
  /** A verified organization on the platform, or a reference record only the organizer keeps (Doc 01, C01). */
  registered: boolean
  competitions: { id: string; name: string }[]
  /** ISO 3166-1 alpha-2, when known. */
  country: string | null
  region: RegionId | null
  /** Shared only when the organization allows it (Doc 13). */
  contact: { name: string; email: string } | null
  /** Participation status; null when it is not known. */
  status: ParticipationStatus | null
}

export interface ParticipantReview {
  id: string
  organizationId: string
  organization: string
  reason: string
}

export interface ParticipantActivity {
  id: string
  organization: string
  summary: string
  at: string
}

export interface ParticipantsData {
  generatedAt: string
  organizations: ParticipantOrganization[]
  reviews: ParticipantReview[]
  activity: ParticipantActivity[]
}

/** "Add Organization": a reference record, optionally linked to a registered organization later (Doc 01). */
export interface NewParticipantOrganization {
  name: string
  type: OrganizationType
  country: string
  competitionId: string | null
  contactEmail: string | null
}

/** "Send Invite": asks an organization to take part in a competition (participation, backend P5.4). */
export interface ParticipantInvite {
  email: string
  type: OrganizationType
  competitionId: string
  message: string | null
}

/* ---------------------------------------------------- Reports & Analytics */

/** What a report covers: the filters of the Reports & Analytics page (dates are local YYYY-MM-DD). */
export interface ReportsFilters {
  competition: string | null
  region: RegionId | 'all'
  from: string
  to: string
}

/**
 * One headline figure for the chosen period. `change` compares it with the prior period of the
 * same length: a percentage for counts, percentage points for rates. Either may be null.
 */
export interface ReportFigure {
  value: number | null
  change: number | null
}

export type ReportKind = 'competition' | 'participation' | 'readiness' | 'audit'

export interface SavedReport {
  id: string
  name: string
  kind: ReportKind
  /** Where the report was saved, e.g. "Organizer workspace". */
  scope: string
  updatedAt: string
}

export interface ReportInsight {
  id: string
  kind: 'events' | 'on-time' | 'check-ins' | 'organizations'
  title: string
  detail: string
}

/** Reports & Analytics (backend P12.4 with the P9 counters; not built yet). */
export interface ReportsData {
  generatedAt: string
  kpis: {
    eventsDelivered: ReportFigure | null
    checkIns: ReportFigure | null
    /** Share of events that started on time, in percent. */
    onTimeStarts: ReportFigure | null
    organizations: ReportFigure | null
  }
  /** One point per month of the period ("2026-11"). */
  trend: { month: string; events: number | null; checkIns: number | null }[]
  /** Share of participation per region, in percent. */
  regions: { region: RegionId; share: number }[]
  insights: ReportInsight[]
  savedReports: SavedReport[]
}

/** "Create Report": saves the current filters as a named report. */
export interface NewReport {
  name: string
  kind: ReportKind
  filters: ReportsFilters
}

/** "Export Report": the current view, or a saved report, as a file. */
export interface ReportExport {
  reportId: string | null
  format: 'pdf' | 'csv'
  filters: ReportsFilters
}

/* ------------------------------------------------------------------------
 * Team & Access (Dashboard 09; backend P12.3, Doc 08). The organizer's members,
 * their roles and permission groups, invitations and access reviews.
 * ---------------------------------------------------------------------- */

/** A member's access: active, invited (not accepted yet) or suspended. Removed members are not listed. */
export type MemberStatus = 'active' | 'invited' | 'suspended'

/** A role the organization can assign (the server's role catalogue). */
export interface TeamRole {
  code: string
  name: string
  /** A privileged role (D-058): an owner's grant of it waits for a second owner's approval. */
  privileged?: boolean
}

export interface TeamMember {
  id: string
  name: string
  email: string
  /** What they do, in the organization's words ("Venue and logistics"); optional. */
  title: string | null
  /** The primary role. */
  role: TeamRole
  /** Every role held, primary first (a member may hold several, D-058). */
  roles: TeamRole[]
  /** The permission group the role belongs to; null when it has none. */
  group: { id: string; name: string } | null
  /** Regions their grants cover; empty means every region. */
  regions: RegionId[]
  /** Competitions their grants cover; empty means every competition of the organization. */
  competitions: { id: string; name: string }[]
  status: MemberStatus
  /** A member's access ends at this instant (temporary access), or when an invitation expires. */
  expiresAt: string | null
  /** The member's version, stated when changing them (409 if someone changed them first); null for invitations. */
  version: number | null
  /** The signed-in member may change this row (their role allows it, it isn't their own, and the member doesn't manage access). */
  manageable: boolean
  /** The signed-in person's own membership. */
  isYou: boolean
}

/**
 * Privileged grants waiting for a second owner (role change, invitation), a member asking for a
 * role (access request) and an ownership transfer (backend P12.3, D-058).
 */
export type AccessRequestKind = 'role-change' | 'invitation' | 'access-request' | 'ownership-transfer'

/** Open: awaiting the ownership nominee, or a decision. The others are closed. */
export type AccessRequestStatus = 'awaiting-nominee' | 'pending' | 'approved' | 'declined' | 'canceled' | 'expired'

/** A decision waiting for an approver. */
export interface AccessRequest {
  id: string
  kind: AccessRequestKind
  status: AccessRequestStatus
  /** The person concerned: the member, or the invited person. */
  person: string
  email: string
  /** The roles asked for, primary first; none for an ownership transfer. */
  roles: TeamRole[]
  requestedBy: string
  /** Why a member asks; empty otherwise. */
  reason: string
  /** The decider's note, or why it was canceled. */
  decisionNote: string
  createdAt: string
  /** Undecided requests lapse at this instant (72 hours). */
  dueAt: string
  /** No owner can approve it: Zoiko decides. */
  awaitsSecurity: boolean
  /** What the signed-in member may do with it. */
  canDecide: boolean
  canAccept: boolean
  canCancel: boolean
}

export interface PermissionGroup {
  id: string
  name: string
  description: string
  members: number
}

export interface TeamAccessData {
  generatedAt: string
  summary: {
    members: number | null
    pendingInvitations: number | null
    reviewsDue: number | null
    groups: number | null
  }
  members: TeamMember[]
  requests: AccessRequest[]
  groups: PermissionGroup[]
  /** Roles the signed-in member may assign (delegation rules: allowlisted, never their own). */
  assignableRoles: TeamRole[]
}

/** "Invite Team Member": one person, one or more roles, for the whole organization (scoped grants: P12.17). */
export interface TeamInvite {
  email: string
  name: string | null
  /** Role codes, primary first. */
  roles: string[]
  /** Quoted in the invitation email; not stored. */
  message: string | null
}

/** The approver's decision on an access request. */
export interface AccessDecision {
  approve: boolean
  note: string | null
}

/** "Request Access": roles the signed-in member asks for, and why. */
export interface AccessAsk {
  roles: string[]
  reason: string | null
}

/**
 * What a team action did: done at once, or an access request now waiting for approval (a
 * privileged role from an owner waits for a second owner, D-058).
 */
export type TeamActionResult = { awaitingApproval: false } | { awaitingApproval: true; request: AccessRequest }

/** One entry of the organization's activity feed about invitations, membership or the organization itself. */
export interface AccessActivityItem {
  id: string
  at: string
  kind: string
  summary: string
}

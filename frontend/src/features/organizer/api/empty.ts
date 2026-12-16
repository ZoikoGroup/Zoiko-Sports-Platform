/**
 * "No data" view models: what each screen renders while its data is not
 * connected. Lists are empty and figures are unknown (null), so screens keep
 * their layout and show "—" or an explanatory empty state. Nothing here is
 * sample content.
 */
import type {
  ActionCenterData,
  CompetitionsData,
  EventDayData,
  FixturesData,
  OrganizerOverview,
  ParticipantsData,
  ReportsData,
  TeamAccessData,
  VenuesData,
} from './types'

const now = () => new Date().toISOString()

export const emptyOverview = (): OrganizerOverview => ({
  generatedAt: now(),
  kpis: {},
  upcomingEvents: [],
  activity: null,
  participation: null,
  alerts: [],
  tasks: { totalPending: null, items: [] },
  recentUpdates: [],
  actionCenter: { open: null },
  notifications: [],
})

export const emptyActionCenter = (): ActionCenterData => ({
  generatedAt: now(),
  summary: null,
  queue: [],
  approvals: [],
  alerts: [],
  deadlines: [],
})

export const emptyCompetitions = (): CompetitionsData => ({
  generatedAt: now(),
  activeCompetitions: null,
  competitions: [],
  attention: [],
  updates: [],
})

export const emptyFixtures = (): FixturesData => ({
  generatedAt: now(),
  summary: null,
  fixtures: [],
  conflicts: [],
  eventDays: [],
})

export const emptyVenues = (): VenuesData => ({
  generatedAt: now(),
  summary: null,
  venues: [],
  venuesTotal: 0,
  attention: [],
  activity: [],
  regions: [],
  competitions: [],
})

export const emptyEventDay = (): EventDayData => ({
  generatedAt: now(),
  sessions: [],
  runOfShow: [],
  exceptions: [],
})

export const emptyParticipants = (): ParticipantsData => ({
  generatedAt: now(),
  organizations: [],
  reviews: [],
  activity: [],
})

export const emptyReports = (): ReportsData => ({
  generatedAt: now(),
  kpis: { eventsDelivered: null, checkIns: null, onTimeStarts: null, organizations: null },
  trend: [],
  regions: [],
  insights: [],
  savedReports: [],
})

export const emptyTeamAccess = (): TeamAccessData => ({
  generatedAt: now(),
  summary: { members: null, pendingInvitations: null, reviewsDue: null, groups: null },
  members: [],
  requests: [],
  groups: [],
  assignableRoles: [],
})

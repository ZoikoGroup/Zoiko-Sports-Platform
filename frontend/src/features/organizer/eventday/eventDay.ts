/**
 * Event-Day Coordination: what the page derives from live data.
 *
 * Until event-day coordination exists (backend P12.2), the page's events come from the events list
 * (GET /api/v1/events/, backend P5.8), each joined with its venue readiness (backend P12.1) when the
 * venue has a checklist. When the events list can't be read (a role without `competition.view`),
 * the readiness rows alone are the events, as before. Nothing here invents a status the server did not
 * give: "today" is the event's own calendar day, and no event is called live because its start
 * time has passed (Doc 01 §03: no status flips merely because the clock advances).
 */
import type { CalendarEvent, CoordinationSession, EventDayData, EventDayRow, EventException, VenueAttentionItem, VenueReadiness } from '../api/types'
import { localDay } from '../format'
import { organizerPath } from '../navigation'
import { awaitsReview } from '../venues/readiness'

/**
 * Opens a readiness record on Venues & Readiness (its details panel). `request` focuses the
 * request-an-update form; `review` focuses that check's review actions.
 */
export const readinessLink = (readinessId: string, request = false, review?: string) =>
  `${organizerPath('venues')}?venue=${encodeURIComponent(readinessId)}${request ? '&request=1' : ''}${review ? `&review=${encodeURIComponent(review)}` : ''}`

/** The tabs of the Today's Events card, in the design's order. */
export const EVENT_TABS = [
  { key: 'today', label: "Today's Events" },
  { key: 'timeline', label: 'Event Timeline' },
  { key: 'operations', label: 'Operations' },
  { key: 'incidents', label: 'Incidents' },
  { key: 'reports', label: 'Reports' },
] as const

export type EventTab = (typeof EVENT_TABS)[number]['key']

export const isEventTab = (value: string | null): value is EventTab => EVENT_TABS.some((t) => t.key === value)

const byStart = (a: EventDayRow, b: EventDayRow) => a.startsAt.localeCompare(b.startsAt) || a.eventId.localeCompare(b.eventId)

const DAY_MS = 86_400_000

/** The UTC calendar date of an instant, YYYY-MM-DD. */
const utcDate = (ms: number) => new Date(ms).toISOString().slice(0, 10)

/**
 * The local start dates the page reads events for: from yesterday (UTC), which covers "today" in
 * every time zone, through the server's 92-day limit.
 */
export function eventsWindow(now: Date): { from: string; to: string } {
  const start = now.getTime() - DAY_MS
  return { from: utcDate(start), to: utcDate(start + 91 * DAY_MS) }
}

const fromReadiness = (r: VenueReadiness): EventDayRow => ({
  eventId: r.eventId,
  event: r.event,
  competitionId: r.competitionId,
  competition: r.competition,
  venueId: r.venueId,
  venue: r.venue,
  city: r.city,
  country: r.country,
  region: r.region,
  timeZone: r.timeZone,
  startsAt: r.startsAt,
  readiness: r,
})

/**
 * The page's events: every event that is scheduled or under way (not a draft, not canceled), with its venue readiness when there is
 * one, plus readiness rows for events outside the events read (beyond 92 days). With no events
 * read (null), the readiness rows alone.
 */
export function eventDayRows(events: CalendarEvent[] | null, readiness: VenueReadiness[]): EventDayRow[] {
  const byEvent = new Map<string, VenueReadiness>()
  for (const r of readiness) if (!byEvent.has(r.eventId)) byEvent.set(r.eventId, r)
  if (events === null) return [...byEvent.values()].map(fromReadiness)
  const rows: EventDayRow[] = events
    .filter((e) => e.status !== 'canceled' && e.status !== 'draft')
    .map((e) => ({
      eventId: e.id,
      event: e.name,
      competitionId: e.competitionId,
      competition: e.competition,
      venueId: e.venueId,
      venue: e.venue,
      city: e.city,
      country: e.country,
      region: e.region,
      timeZone: e.timeZone,
      startsAt: e.startsAt,
      readiness: byEvent.get(e.id) ?? null,
    }))
  const read = new Set(events.map((e) => e.id))
  for (const r of byEvent.values()) if (!read.has(r.eventId)) rows.push(fromReadiness(r))
  return rows
}

/** Days from `now` to the event's start, counted in the event's own calendar (0 = today). */
export function dayOffset(row: Pick<EventDayRow, 'startsAt' | 'timeZone'>, now: Date): number {
  const toUtcDay = (day: string) => {
    const [y, m, d] = day.split('-').map(Number)
    return Date.UTC(y, m - 1, d)
  }
  const event = toUtcDay(localDay(row.startsAt, row.timeZone))
  const today = toUtcDay(localDay(now.toISOString(), row.timeZone))
  return Math.round((event - today) / DAY_MS)
}

/** Events starting today in their own time zone, earliest first. */
export const eventsToday = (rows: EventDayRow[], now: Date) => rows.filter((r) => dayOffset(r, now) === 0).sort(byStart)

/** The first event on a later day than today (the design's "Next Event" card). */
export const nextEventAfterToday = (rows: EventDayRow[], now: Date) =>
  rows.filter((r) => dayOffset(r, now) > 0).sort(byStart)[0] ?? null

/** Today's and later events (for "Change Selected Event"), earliest first. */
export const currentAndUpcoming = (rows: EventDayRow[], now: Date) => rows.filter((r) => dayOffset(r, now) >= 0).sort(byStart)

/**
 * The event the page coordinates: the one in the address if it is known, else the first of
 * today's events still to start (or today's last one), else the next event after today.
 */
export function pickEvent(rows: EventDayRow[], requested: string | null, now: Date): EventDayRow | null {
  if (requested) {
    const match = rows.find((r) => r.eventId === requested)
    if (match) return match
  }
  const today = eventsToday(rows, now)
  if (today.length > 0) return today.find((r) => new Date(r.startsAt) >= now) ?? today[today.length - 1]
  return nextEventAfterToday(rows, now)
}

/** "Today", "Tomorrow", "In 6 days", "Yesterday", "3 days ago". */
export function relativeDay(offset: number): string {
  if (offset === 0) return 'Today'
  if (offset === 1) return 'Tomorrow'
  if (offset === -1) return 'Yesterday'
  return offset > 0 ? `In ${offset} days` : `${-offset} days ago`
}

/** "UTC−8", "UTC+5:30", "UTC": the zone's offset at that instant. */
export function utcOffset(date: Date, timeZone: string): string {
  const name =
    new Intl.DateTimeFormat('en-US', { timeZone, timeZoneName: 'shortOffset' }).formatToParts(date).find((p) => p.type === 'timeZoneName')?.value ?? ''
  const match = name.match(/^GMT(?:([+-])(\d{1,2}(?::\d{2})?))?$/)
  if (!match) return name
  return match[1] ? `UTC${match[1] === '-' ? '−' : '+'}${match[2]}` : 'UTC'
}

/** "Wednesday, November 18, 2026" in the event's zone. */
export const longDate = (iso: string, timeZone: string) =>
  new Intl.DateTimeFormat('en-US', { timeZone, weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }).format(new Date(iso))

/** "10:00 AM" in a zone (or the viewer's own when omitted). */
export const clock = (iso: string | Date, timeZone?: string) =>
  new Intl.DateTimeFormat('en-US', { timeZone, hour: 'numeric', minute: '2-digit' }).format(typeof iso === 'string' ? new Date(iso) : iso)

/** One thing the organizer must decide or chase for an event, from venue readiness. */
export interface DecisionItem {
  id: string
  kind: 'review' | 'follow-up'
  title: string
  detail: string
  severity: 'high' | 'medium' | 'low'
  /** The readiness record it belongs to (opens it on Venues & Readiness). */
  readinessId: string
  /** The submitted check to review (review items only). */
  checkId?: string
}

const SEVERITY_ORDER = { high: 0, medium: 1, low: 2 } as const

/**
 * What needs the organizer for this event: readiness problems to follow up (changes requested,
 * or open past due: the server's Needs Attention items), then checks the venue submitted that
 * await the organizer's review. Highest severity first.
 */
export function decisionsFor(row: VenueReadiness | null, attention: VenueAttentionItem[]): DecisionItem[] {
  if (!row) return []
  const followUps: DecisionItem[] = attention
    .filter((a) => a.readinessId === row.id)
    .map((a): DecisionItem => ({ id: `attention-${a.id}`, kind: 'follow-up', title: a.detail, detail: `${a.venue} · needs follow-up`, severity: a.severity, readinessId: row.id }))
    .sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity])
  const reviews: DecisionItem[] = (row.checkList ?? [])
    .filter(awaitsReview)
    .map((c): DecisionItem => ({ id: `review-${c.id}`, kind: 'review', title: c.title, detail: `Submitted by ${row.venue} · review is pending`, severity: 'medium', readinessId: row.id, checkId: c.id }))
  return [...followUps, ...reviews]
}

/** Venue readiness of an event as the checklist shows it: accepted of shared checks. */
export function venueChecks(row: VenueReadiness | null): { complete: number; total: number } | null {
  if (!row) return null
  if (row.checkList) return { complete: row.checkList.filter((c) => c.state === 'complete').length, total: row.checkList.length }
  return row.checks
}

/** The event-day checklist's sections. Only venue readiness has a source today (backend P12.1). */
export const CHECKLIST_SECTIONS = [
  { key: 'venue', label: 'Venue & Facility Readiness', connected: true },
  { key: 'staffing', label: 'Staffing & Accreditation', connected: false },
  { key: 'safety', label: 'Safety, Security & Medical', connected: false },
  { key: 'broadcast', label: 'Broadcast & Media Setup', connected: false },
  { key: 'post-event', label: 'Post-Event Operations', connected: false },
] as const

/** Figures that need event-day coordination, for the given events; null while it is not connected. */
export function coordinationFigures(data: EventDayData | null, eventIds: Set<string>) {
  if (!data) return { onSchedule: null, activeIncidents: null, liveOperations: null, urgentExceptions: null }
  const sessions = data.sessions.filter((s: CoordinationSession) => eventIds.has(s.eventId))
  const open = data.exceptions.filter((e: EventException) => eventIds.has(e.eventId) && e.status !== 'resolved')
  return {
    onSchedule: sessions.filter((s) => s.onSchedule === true).length,
    activeIncidents: open.length,
    liveOperations: sessions.filter((s) => s.state === 'active').length,
    urgentExceptions: open.filter((e) => e.severity !== 'normal').length,
  }
}

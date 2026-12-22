import { ArrowRight, CalendarDays, ChartColumn, CircleCheck, ClipboardCheck, Clock, Ellipsis, Plus, Radio, RefreshCw, TriangleAlert, UsersRound, type LucideIcon } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type RefObject } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useAuth } from '../../../auth/AuthContext'
import { hasPermission } from '../../../auth/roles'
import { StadiumIcon } from '../../../components/icons'
import { emptyVenues } from '../api/empty'
import type { CalendarEvent, EventDayData, EventDayRow, ReadinessStatus, VenuesData } from '../api/types'
import { MAX_VENUES, useEventDay, useEventsByDate, useReadinessDetail, useVenues } from '../api/useOrganizerOverview'
import { useAvailability } from '../components/availability'
import { EmptyMessage, NotConnectedNotice, ResourceView } from '../components/DataState'
import { FieldSelect } from '../components/FieldSelect'
import { Menu } from '../components/Menu'
import { REGION_LABELS, zoneAbbreviation } from '../format'
import { organizerPath } from '../navigation'
import { HeroBanner } from '../overview/HeroBanner'
import { useDocumentTitle, useOrganizerShell } from '../shellContext'
import { isReadinessStatus, placeLabel, READINESS_LABELS, READINESS_STATUSES, venueTone } from '../venues/readiness'
import { useAutoRefresh, type RefreshState } from '../venues/useAutoRefresh'
import {
  clock,
  coordinationFigures,
  currentAndUpcoming,
  decisionsFor,
  EVENT_TABS,
  eventDayRows,
  eventsToday,
  eventsWindow,
  isEventTab,
  nextEventAfterToday,
  pickEvent,
  readinessLink,
  utcOffset,
  venueChecks,
  type EventTab,
} from './eventDay'
import { Checklist, CoordinationHub, Decisions, NextEvent, RunOfShow, SelectedEvent, SummaryCards } from './EventDayPanels'

const STATUS_ICONS: Record<ReadinessStatus, LucideIcon> = {
  ready: CircleCheck,
  'pending-review': Clock,
  'needs-attention': TriangleAlert,
}

/** The current time, ticking every 30 seconds (venue-local clocks, "today", what starts next). */
function useNow(intervalMs = 30_000) {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), intervalMs)
    return () => window.clearInterval(id)
  }, [intervalMs])
  return now
}

/** "Updated 10:42 AM" in the viewer's own clock. */
const viewerClock = (iso: string) => clock(iso)

function StatusLine({ generatedAt, scope, refresh, onRefresh }: { generatedAt: string; scope: string | null; refresh: RefreshState; onRefresh: () => void }) {
  return (
    <div className="org-vr-status" data-testid="ed-status">
      <p className="org-vr-status__scope">{scope ? <>Showing <strong>{scope}</strong></> : 'Showing all regions'}</p>
      <p className="org-vr-status__fresh" aria-live="polite">
        <span data-testid="ed-updated">
          {refresh === 'failed'
            ? `Couldn't refresh. Showing data from ${viewerClock(generatedAt)}.`
            : refresh === 'refreshing'
              ? 'Updating…'
              : `Updated ${viewerClock(generatedAt)}`}
        </span>
        <button type="button" className="org-card__tool" onClick={onRefresh} disabled={refresh === 'refreshing'} aria-label="Refresh event-day data">
          <RefreshCw size={17} aria-hidden="true" className={refresh === 'refreshing' ? 'is-spinning' : undefined} />
        </button>
      </p>
    </div>
  )
}

/* ------------------------------------------------------- Today's events card */

interface EventsCardProps {
  tab: EventTab
  onTab: (tab: EventTab) => void
  /** Today's events in the region (before this card's own filters). */
  today: EventDayRow[]
  /** The events come from the events list (false: only events whose venue shares readiness). */
  allEvents: boolean
  selectedEventId: string | null
  onSelect: (eventId: string) => void
  filters: { competition: string | null; venue: string | null; status: ReadinessStatus | null }
  onFilter: (changes: Record<string, string | null>) => void
  /** Event-day coordination data, or null while it is not connected (backend P12.2). */
  coordination: EventDayData | null
  now: Date
  headingRef: RefObject<HTMLHeadingElement | null>
}

function EventsCard(props: EventsCardProps) {
  const { tab, onTab, headingRef } = props
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([])

  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const last = EVENT_TABS.length - 1
    const target = event.key === 'ArrowRight' ? (index === last ? 0 : index + 1) : event.key === 'ArrowLeft' ? (index === 0 ? last : index - 1) : event.key === 'Home' ? 0 : event.key === 'End' ? last : null
    if (target === null) return
    event.preventDefault()
    onTab(EVENT_TABS[target].key)
    tabRefs.current[target]?.focus()
  }

  return (
    <section className="org-card org-ed-events" aria-labelledby="ed-events-title" id="ed-events" data-testid="ed-events">
      <header className="org-card__head org-ed-events__head">
        <CalendarDays className="org-card__icon" size={26} aria-hidden="true" />
        <h2 id="ed-events-title" className="org-card__title" ref={headingRef} tabIndex={-1}>
          Today&apos;s Events
        </h2>
        <div className="org-ed-tabs" role="tablist" aria-label="Event-day views">
          {EVENT_TABS.map((t, index) => (
            <button
              key={t.key}
              ref={(el) => {
                tabRefs.current[index] = el
              }}
              type="button"
              role="tab"
              id={`ed-tab-${t.key}`}
              aria-selected={tab === t.key}
              aria-controls="ed-tabpanel"
              tabIndex={tab === t.key ? 0 : -1}
              className="org-vr-tab org-ed-tab"
              onClick={() => onTab(t.key)}
              onKeyDown={(e) => onKeyDown(e, index)}
              data-testid={`ed-tab-${t.key}`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </header>
      <div id="ed-tabpanel" role="tabpanel" aria-labelledby={`ed-tab-${tab}`} className="org-ed-events__panel">
        {tab === 'today' && <TodayPanel {...props} />}
        {tab === 'timeline' && <TimelinePanel today={props.today} onSelect={props.onSelect} />}
        {tab === 'operations' && <OperationsPanel today={props.today} coordination={props.coordination} />}
        {tab === 'incidents' && <IncidentsPanel today={props.today} coordination={props.coordination} now={props.now} />}
        {tab === 'reports' && <ReportsPanel />}
      </div>
    </section>
  )
}

function TodayPanel({ today, allEvents, selectedEventId, onSelect, filters, onFilter }: EventsCardProps) {
  const live = useAvailability() === 'live'
  const competitions = useMemo(() => uniqueOptions(today.map((e) => [e.competitionId, e.competition])), [today])
  const venues = useMemo(() => uniqueOptions(today.map((e) => [e.venueId, e.venue])), [today])
  const rows = today.filter(
    (e) =>
      (!filters.competition || e.competitionId === filters.competition) &&
      (!filters.venue || e.venueId === filters.venue) &&
      (!filters.status || e.readiness?.status === filters.status),
  )

  return (
    <>
      <div className="org-vr-filters org-ed-filters" role="group" aria-label="Filter today's events">
        <FieldSelect label="Competition" value={filters.competition ?? 'all'} options={[{ value: 'all', label: 'All Competitions' }, ...competitions]} onChange={(v) => onFilter({ competition: v === 'all' ? null : v })} />
        <FieldSelect label="Venue" value={filters.venue ?? 'all'} options={[{ value: 'all', label: 'All Venues' }, ...venues]} onChange={(v) => onFilter({ venue: v === 'all' ? null : v })} />
        <FieldSelect
          label="Readiness"
          value={filters.status ?? 'all'}
          options={[{ value: 'all', label: 'All Readiness' }, ...READINESS_STATUSES.map((s) => ({ value: s, label: READINESS_LABELS[s] }))]}
          onChange={(v) => onFilter({ status: isReadinessStatus(v) ? v : null })}
        />
        <span className="org-ed-switch">
          <button type="button" role="switch" aria-checked="false" disabled aria-describedby="ed-live-only-note" className="org-ed-switch__track" data-testid="ed-live-only">
            <span className="org-ed-switch__thumb" />
          </button>
          <span className="org-ed-switch__label">
            Show Live Only
            <span id="ed-live-only-note" className="org-ed-switch__note">
              Needs event-day coordination
            </span>
          </span>
        </span>
      </div>

      {today.length === 0 ? (
        <EmptyMessage>No events today.</EmptyMessage>
      ) : rows.length === 0 ? (
        <div className="org-empty">
          <p>No events match these filters.</p>
        </div>
      ) : (
        <div className="org-vr-queue__scroll">
          <table className="org-table org-ed-table">
            <caption className="visually-hidden">Today&apos;s events, earliest first, in each venue&apos;s local time</caption>
            <thead>
              <tr>
                <th scope="col">Time (Local)</th>
                <th scope="col">Competition / Event</th>
                <th scope="col">Venue</th>
                <th scope="col">Readiness</th>
                <th scope="col">Operations</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((e) => {
                const status = e.readiness?.status ?? null
                const StatusIcon = status ? STATUS_ICONS[status] : null
                const selected = e.eventId === selectedEventId
                const start = new Date(e.startsAt)
                return (
                  <tr key={e.eventId} data-testid="ed-event-row" aria-current={selected ? 'true' : undefined} className={selected ? 'is-selected' : undefined}>
                    <td className="org-ed-when">
                      <strong>{clock(e.startsAt, e.timeZone)}</strong>
                      <span>({zoneAbbreviation(start, e.timeZone)})</span>
                    </td>
                    <th scope="row" className="org-vr-event org-ed-event-cell">
                      <button type="button" className="org-table__link" onClick={() => onSelect(e.eventId)}>
                        {e.event}
                      </button>
                      <span>{e.competition}</span>
                    </th>
                    <td>
                      <span className="org-vr-venue">
                        <span className={`org-vr-tile org-vr-tile--${venueTone(e.venueId)}`} aria-hidden="true">
                          <StadiumIcon size={18} />
                        </span>
                        <span className="org-ed-venue-text">
                          <strong>{e.venue}</strong>
                          <span>{placeLabel(e)}</span>
                        </span>
                      </span>
                    </td>
                    <td>
                      {status && StatusIcon ? (
                        <span className={`org-status org-status--vr-${status}`}>
                          <StatusIcon size={15} aria-hidden="true" />
                          {READINESS_LABELS[status]}
                        </span>
                      ) : (
                        <span className="org-ed-no-checklist" data-testid="ed-no-readiness">
                          No checklist
                        </span>
                      )}
                    </td>
                    <td className="org-table__go">
                      <span className="org-ed-ops">
                        <button
                          type="button"
                          className={`org-card__tool${selected ? ' is-active' : ''}`}
                          aria-pressed={selected}
                          aria-label={`Coordinate ${e.event}`}
                          title="Coordinate this event"
                          onClick={() => onSelect(e.eventId)}
                        >
                          <Radio size={18} aria-hidden="true" />
                        </button>
                        <Menu label={`More for ${e.event}`} trigger={<Ellipsis size={20} aria-hidden="true" />} triggerClassName="org-card__tool" align="end">
                          {(close) => (
                            <>
                              {e.readiness && (
                                <Link role="menuitem" className="org-menu__item" to={readinessLink(e.readiness.id)} onClick={close}>
                                  View venue readiness
                                </Link>
                              )}
                              <Link role="menuitem" className="org-menu__item" to={organizerPath('fixtures')} onClick={close}>
                                Open Fixtures &amp; Schedule
                              </Link>
                            </>
                          )}
                        </Menu>
                      </span>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      {live && !allEvents && (
        <p className="org-ed-source" data-testid="ed-source">
          Showing only events whose venue shares readiness with you: your organization&apos;s event list couldn&apos;t be read.
        </p>
      )}
    </>
  )
}

const uniqueOptions = (pairs: [string, string][]) =>
  [...new Map(pairs)].map(([value, label]) => ({ value, label })).sort((a, b) => a.label.localeCompare(b.label))

/** Today's events on one timeline in the viewer's own time, with each venue's local time beside it. */
function TimelinePanel({ today, onSelect }: { today: EventDayRow[]; onSelect: (eventId: string) => void }) {
  if (today.length === 0) return <EmptyMessage>No events today.</EmptyMessage>
  return (
    <ol className="org-ed-timeline" data-testid="ed-timeline">
      {today.map((e) => {
        const start = new Date(e.startsAt)
        return (
          <li key={e.eventId} className="org-ed-timeline__item">
            <time dateTime={e.startsAt} className="org-ed-timeline__time">
              {clock(start)}
              <span>your time</span>
            </time>
            <span className="org-ed-timeline__dot" aria-hidden="true" />
            <button type="button" className="org-ed-timeline__body" onClick={() => onSelect(e.eventId)}>
              <strong>{e.event}</strong>
              <span>
                {e.venue} · {clock(start, e.timeZone)} {zoneAbbreviation(start, e.timeZone)} ({utcOffset(start, e.timeZone)}) at the venue
              </span>
            </button>
          </li>
        )
      })}
    </ol>
  )
}

const UNAVAILABLE = 'Event-day coordination isn’t connected yet.'

function OperationsPanel({ today, coordination }: { today: EventDayRow[]; coordination: EventDayData | null }) {
  if (!coordination) {
    return (
      <p className="org-empty" data-testid="ed-operations-unavailable">
        {UNAVAILABLE} Each event&apos;s coordination session (planned, active, closed) and whether it runs on schedule will appear here.
      </p>
    )
  }
  const sessions = today.map((e) => ({ event: e, session: coordination.sessions.find((s) => s.eventId === e.eventId) ?? null }))
  if (sessions.length === 0) return <p className="org-empty">No events today.</p>
  return (
    <ul className="org-list org-ed-plain-list">
      {sessions.map(({ event, session }) => (
        <li key={event.eventId} className="org-list__row">
          <span className="org-list__text">
            <strong>{event.event}</strong>
          </span>
          <span className="org-list__meta">
            {session ? `${session.state.charAt(0).toUpperCase()}${session.state.slice(1)}${session.onSchedule === false ? ' · behind schedule' : session.onSchedule ? ' · on schedule' : ''}` : 'No session'}
          </span>
        </li>
      ))}
    </ul>
  )
}

function IncidentsPanel({ today, coordination, now }: { today: EventDayRow[]; coordination: EventDayData | null; now: Date }) {
  const ids = new Set(today.map((e) => e.eventId))
  const items = coordination ? coordination.exceptions.filter((x) => ids.has(x.eventId) && x.status !== 'resolved') : []
  return (
    <>
      <div className="org-ed-incidents__bar">
        <button type="button" className="org-btn org-btn--secondary" disabled={!coordination} aria-describedby={coordination ? undefined : 'ed-log-note'}>
          <Plus size={18} aria-hidden="true" /> Log exception
        </button>
        {!coordination && (
          <span id="ed-log-note" className="org-ed-switch__note">
            Logging exceptions needs event-day coordination.
          </span>
        )}
      </div>
      {!coordination ? (
        <p className="org-empty" data-testid="ed-incidents-unavailable">
          {UNAVAILABLE} Open exceptions for today&apos;s events, their severity, owner and review deadline will appear here. For an immediate physical risk, follow the venue&apos;s emergency procedures.
        </p>
      ) : items.length === 0 ? (
        <p className="org-empty">No open exceptions today.</p>
      ) : (
        <ul className="org-list org-ed-plain-list">
          {items.map((x) => (
            <li key={x.id} className="org-list__row">
              <span className={`org-priority org-priority--${x.severity === 'normal' ? 'low' : 'high'}`}>{x.severity.charAt(0).toUpperCase() + x.severity.slice(1)}</span>
              <span className="org-list__text">
                <strong>{x.summary}</strong>
              </span>
              <span className="org-list__meta">{x.reviewDueAt ? `Review by ${clock(x.reviewDueAt)}${new Date(x.reviewDueAt) < now ? ' (overdue)' : ''}` : 'No review deadline'}</span>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

function ReportsPanel() {
  return (
    <div className="org-empty" data-testid="ed-reports">
      <p>The event close-out record (milestones, exceptions and their outcomes) is a report in Reports &amp; Analytics. It appears once event-day coordination and reports are connected.</p>
      <Link className="org-btn org-btn--secondary" to={organizerPath('reports')}>
        <ChartColumn size={18} aria-hidden="true" /> Open Reports &amp; Analytics
      </Link>
    </div>
  )
}

/* ------------------------------------------------------------------- Page */

interface ViewProps {
  data: VenuesData
  refresh: (options?: { quiet?: boolean }) => Promise<VenuesData | null>
  /** The organization's events (GET /api/v1/events/), or null when they can't be read. */
  events: CalendarEvent[] | null
  refreshEvents: (options?: { quiet?: boolean }) => Promise<unknown>
  /** Event-day coordination data, or null while it is not connected. */
  coordination: EventDayData | null
}

function EventDayView({ data, refresh, events, refreshEvents, coordination }: ViewProps) {
  const now = useNow()
  const { region } = useOrganizerShell()
  const [params, setParams] = useSearchParams()
  const live = useAvailability() === 'live'
  const { session } = useAuth()
  const canRequest = hasPermission(session, 'readiness.request_update')
  const eventsHeading = useRef<HTMLHeadingElement>(null)
  const hubHeading = useRef<HTMLHeadingElement>(null)

  const update = (changes: Record<string, string | null>, push = false) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        for (const [k, v] of Object.entries(changes)) {
          if (v === null) next.delete(k)
          else next.set(k, v)
        }
        return next
      },
      { replace: !push },
    )

  // The workspace's region (top bar) scopes the whole page.
  const rows = useMemo(() => eventDayRows(events, data.venues).filter((e) => region === 'all' || e.region === region), [events, data.venues, region])
  const today = eventsToday(rows, now)
  const selected = pickEvent(rows, params.get('event'), now)
  // The selected event's checks (submitted ones become review decisions) come from its details read.
  const detail = useReadinessDetail(selected?.readiness?.id ?? null)
  const selectedWithChecks = detail.record ?? selected?.readiness ?? null
  const refreshDetail = detail.refresh
  const refreshAll = useCallback(
    async (options?: { quiet?: boolean }) => (await Promise.all([refresh(options), refreshEvents(options), refreshDetail({ quiet: true })]))[0],
    [refresh, refreshEvents, refreshDetail],
  )
  const { state: refreshState, refreshNow } = useAutoRefresh(refreshAll, live)
  const next = nextEventAfterToday(rows, now)
  const tabParam = params.get('tab')
  const tab: EventTab = isEventTab(tabParam) ? tabParam : 'today'
  const statusParam = params.get('status')

  const todayIds = new Set(today.map((e) => e.eventId))
  const todayReadiness = new Set(today.flatMap((e) => (e.readiness ? [e.readiness.id] : [])))
  const coordinationFigs = coordinationFigures(coordination, todayIds)
  const readinessProblems = data.attention.filter((a) => a.readinessId !== null && todayReadiness.has(a.readinessId)).length
  const figures = {
    eventsToday: live ? today.length : null,
    onSchedule: coordinationFigs.onSchedule,
    activeIncidents: coordinationFigs.activeIncidents,
    immediateAction: live ? readinessProblems + (coordinationFigs.urgentExceptions ?? 0) : null,
    liveOperations: coordinationFigs.liveOperations,
    immediateReadinessOnly: coordination === null,
  }
  const milestones = coordination && selected ? coordination.runOfShow.filter((m) => m.eventId === selected.eventId).sort((a, b) => a.plannedAt.localeCompare(b.plannedAt)) : null

  const showEvents = (changes: Record<string, string | null> = {}) => {
    update(changes)
    document.getElementById('ed-events')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    eventsHeading.current?.focus({ preventScroll: true })
  }
  const select = (eventId: string) => update({ event: eventId }, true)

  return (
    <div className="org-overview org-vr org-ed" data-testid="event-day-page">
      <HeroBanner
        eyebrow="Event-Day Coordination"
        title="Event-Day Coordination"
        subtitle="Plan, deploy and manage all operational activities on event day — in real time."
        art="stadium"
      >
        <button type="button" className="org-btn org-btn--primary" onClick={() => showEvents({ tab: null })}>
          <ClipboardCheck size={22} aria-hidden="true" />
          Manage Event Day
        </button>
        <button type="button" className="org-btn org-btn--ghost" onClick={() => showEvents({ tab: 'operations' })}>
          <Radio size={22} aria-hidden="true" />
          Live Operations
        </button>
        <button
          type="button"
          className="org-btn org-btn--ghost"
          onClick={() => {
            document.getElementById('ed-hub-title')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
            hubHeading.current?.focus({ preventScroll: true })
          }}
        >
          <UsersRound size={22} aria-hidden="true" />
          Coordination Hub
        </button>
      </HeroBanner>

      <NotConnectedNotice />
      {live && coordination === null && (
        <p className="org-banner org-banner--info" role="status" data-testid="ed-partial">
          <Radio size={20} aria-hidden="true" />
          <span>
            <strong>{events !== null ? 'Events, venues and readiness are live.' : 'Venues and readiness are live.'}</strong> Run of show, incidents, on-schedule status and live operations appear when event-day coordination is connected.
          </span>
        </p>
      )}

      {live && <StatusLine generatedAt={data.generatedAt} scope={region === 'all' ? null : REGION_LABELS[region]} refresh={refreshState} onRefresh={() => void refreshNow()} />}

      <SelectedEvent event={selected} options={currentAndUpcoming(rows, now)} now={now} onChange={select} />

      <SummaryCards figures={figures} />

      <div className="org-ed__grid">
        <div className="org-ed__events">
          <EventsCard
            tab={tab}
            onTab={(t) => update({ tab: t === 'today' ? null : t })}
            today={today}
            allEvents={events !== null}
            selectedEventId={selected?.eventId ?? null}
            onSelect={select}
            filters={{ competition: params.get('competition'), venue: params.get('venue'), status: isReadinessStatus(statusParam) ? statusParam : null }}
            onFilter={(changes) => update(changes)}
            coordination={coordination}
            now={now}
            headingRef={eventsHeading}
          />
          <NextEvent event={next} now={now} onSelect={select} />
        </div>
        <div className="org-ed__ros">
          <RunOfShow event={selected} milestones={milestones} onViewTimeline={() => showEvents({ tab: 'timeline' })} />
        </div>
        <div className="org-ed__side">
          <Decisions
            event={selected}
            items={decisionsFor(selectedWithChecks, data.attention)}
            canRequest={canRequest}
            canReview={hasPermission(session, 'readiness.review')}
            coordinationLive={coordination !== null}
          />
          <Checklist event={selected} venue={venueChecks(selectedWithChecks)} />
        </div>
        <div className="org-ed__hub">
          <CoordinationHub onIncidents={() => showEvents({ tab: 'incidents' })} headingRef={hubHeading} />
        </div>
      </div>

      <p className="org-ed-footnote">
        Need the full readiness picture? <Link to={organizerPath('venues')}>Open Venues &amp; Readiness <ArrowRight size={14} aria-hidden="true" /></Link>
      </p>
    </div>
  )
}

function EventDaySkeleton() {
  return (
    <div className="org-overview" aria-busy="true">
      <span role="status" className="visually-hidden">
        Loading event-day coordination
      </span>
      <div className="org-skeleton org-skeleton--hero" />
      <div className="org-skeleton org-skeleton--kpi" />
      <div className="org-stats org-stats--five">
        {[0, 1, 2, 3, 4].map((i) => (
          <div key={i} className="org-skeleton org-skeleton--kpi" />
        ))}
      </div>
      <div className="org-vr__layout">
        <div className="org-skeleton org-skeleton--card-lg" />
        <div className="org-skeleton org-skeleton--card-lg" />
      </div>
    </div>
  )
}

/**
 * Event-Day Coordination (Doc 07): one event at a time, its run of show, what needs a decision,
 * and today's events. Events (backend P5.8), venues and readiness (P12.1) are live; coordination
 * sessions, milestones and exceptions arrive with backend P12.2.
 */
export function EventDayPage() {
  const { region } = useOrganizerShell()
  // Every event of the workspace's region (up to the server's largest queue), soonest first.
  const venues = useVenues({ region, limit: MAX_VENUES })
  // Read once per page visit: "today" in every zone, and the 92 days after it.
  const [range] = useState(() => eventsWindow(new Date()))
  const events = useEventsByDate(range.from, range.to)
  const eventDay = useEventDay()
  useDocumentTitle('Event-Day Coordination')
  const coordination = eventDay.status === 'ready' ? eventDay.data : null

  // Wait for the events list too, so the page does not first show the readiness rows alone.
  if (events.status === 'loading' && venues.status !== 'error') return <EventDaySkeleton />
  return (
    <ResourceView resource={venues} skeleton={<EventDaySkeleton />} errorTitle="We couldn't load event-day coordination" empty={emptyVenues}>
      {(data) => (
        <EventDayView
          data={data}
          refresh={venues.refresh}
          events={events.status === 'ready' ? events.data : null}
          refreshEvents={events.refresh}
          coordination={coordination}
        />
      )}
    </ResourceView>
  )
}


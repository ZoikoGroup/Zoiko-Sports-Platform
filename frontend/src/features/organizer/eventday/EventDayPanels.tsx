/**
 * The Event-Day Coordination page's cards. Each card shows live data where the backend has it
 * (events, venues and readiness: backend P12.1) and its "not connected" state where it does not
 * (run of show, exceptions, coordination sessions: backend P12.2).
 */
import {
  ArrowRight,
  Bell,
  CalendarCheck,
  CalendarClock,
  ChevronRight,
  Circle,
  CircleCheck,
  CircleDot,
  ClipboardList,
  Clock,
  ListChecks,
  MapPin,
  Megaphone,
  MessagesSquare,
  NotebookPen,
  Radio,
  ShieldAlert,
  TriangleAlert,
  UsersRound,
  type LucideIcon,
} from 'lucide-react'
import type { ReactNode, RefObject } from 'react'
import { Link } from 'react-router-dom'
import { StadiumIcon } from '../../../components/icons'
import type { EventDayRow, MilestoneState, RunOfShowItem } from '../api/types'
import { useAvailability } from '../components/availability'
import { EmptyMessage, Metric } from '../components/DataState'
import { FieldSelect } from '../components/FieldSelect'
import { formatCount } from '../format'
import { organizerPath } from '../navigation'
import { percent, placeLabel } from '../venues/readiness'
import { CHECKLIST_SECTIONS, clock, dayOffset, longDate, readinessLink, relativeDay, utcOffset, type DecisionItem } from './eventDay'

/* ------------------------------------------------------------- Summary cards */

export interface EventDayFigures {
  eventsToday: number | null
  onSchedule: number | null
  activeIncidents: number | null
  immediateAction: number | null
  liveOperations: number | null
  /** Immediate action counts venue readiness only (exceptions are not connected). */
  immediateReadinessOnly: boolean
}

const CARDS: { key: keyof Omit<EventDayFigures, 'immediateReadinessOnly'>; label: string; icon: LucideIcon; tone: string; testId: string }[] = [
  { key: 'eventsToday', label: 'Events Today', icon: CalendarCheck, tone: 'violet', testId: 'today' },
  { key: 'onSchedule', label: 'Running On Schedule', icon: CircleCheck, tone: 'green', testId: 'on-schedule' },
  { key: 'activeIncidents', label: 'Active Incidents', icon: UsersRound, tone: 'blue', testId: 'incidents' },
  { key: 'immediateAction', label: 'Requires Immediate Action', icon: TriangleAlert, tone: 'orange', testId: 'action' },
  { key: 'liveOperations', label: 'Live Operations', icon: Radio, tone: 'red', testId: 'live' },
]

export function SummaryCards({ figures }: { figures: EventDayFigures }) {
  return (
    <section className="org-stats org-stats--five" aria-label="Event-day summary">
      {CARDS.map(({ key, label, icon: Icon, tone, testId }) => (
        <article key={key} className={`org-stat org-stat--${tone} org-vr-stat org-ed-stat`} data-testid={`ed-stat-${testId}`}>
          <span className="org-vr-stat__icon" aria-hidden="true">
            <Icon size={28} strokeWidth={1.9} />
          </span>
          <p className="org-stat__body">
            <strong>
              <Metric value={figures[key]} />
            </strong>
            <span>{label}</span>
            {key === 'immediateAction' && figures.immediateReadinessOnly && figures.immediateAction !== null && (
              <small className="org-ed-stat__note">Venue readiness only</small>
            )}
          </p>
        </article>
      ))}
    </section>
  )
}

/* ------------------------------------------------------- Selected event bar */

interface SelectedEventProps {
  event: EventDayRow | null
  /** Today's and later events, for "Change Selected Event". */
  options: EventDayRow[]
  now: Date
  onChange: (eventId: string) => void
}

export function SelectedEvent({ event, options, now, onChange }: SelectedEventProps) {
  const live = useAvailability() === 'live'
  if (!event) {
    return (
      <section className="org-card org-ed-event" aria-label="Selected event" data-testid="ed-event">
        <span className="org-ed-event__pin" aria-hidden="true">
          <MapPin size={24} />
        </span>
        <p className="org-ed-event__none">
          {live ? 'No event to coordinate: none of your events is today or later.' : "Live data isn't connected yet."}
        </p>
      </section>
    )
  }
  const offset = dayOffset(event, now)
  const zone = utcOffset(now, event.timeZone)
  const choices = options.some((o) => o.eventId === event.eventId) ? options : [event, ...options]
  return (
    <section className="org-card org-ed-event" aria-label="Selected event" data-testid="ed-event">
      <span className="org-ed-event__pin" aria-hidden="true">
        <MapPin size={24} />
      </span>
      <div className="org-ed-event__text">
        <h2 className="org-ed-event__name">{event.event}</h2>
        <p className="org-ed-event__meta">
          <span>
            {event.venue} · {placeLabel(event)}
          </span>
          <span>{longDate(event.startsAt, event.timeZone)}</span>
          <span data-testid="ed-venue-time">
            Venue-local time: {clock(now, event.timeZone)} ({zone})
          </span>
        </p>
      </div>
      <span className={`org-ed-day org-ed-day--${offset === 0 ? 'today' : offset > 0 ? 'upcoming' : 'past'}`} data-testid="ed-event-day">
        {offset === 0 ? <CircleDot size={14} aria-hidden="true" /> : <CalendarClock size={14} aria-hidden="true" />}
        {relativeDay(offset)} · starts {clock(event.startsAt, event.timeZone)}
      </span>
      <FieldSelect
        label="Change selected event"
        value={event.eventId}
        options={choices.map((o) => ({ value: o.eventId, label: `${o.event} · ${relativeDay(dayOffset(o, now))}` }))}
        onChange={onChange}
      />
    </section>
  )
}

/* -------------------------------------------------------------- Run of show */

const MILESTONE_ICONS: Record<MilestoneState, LucideIcon> = {
  done: CircleCheck,
  'in-progress': Clock,
  pending: Circle,
  skipped: Circle,
}

const MILESTONE_LABELS: Record<MilestoneState, string> = {
  done: 'Done',
  'in-progress': 'In progress',
  pending: 'Pending',
  skipped: 'Skipped',
}

interface RunOfShowProps {
  event: EventDayRow | null
  /** The event's milestones, or null while event-day coordination is not connected. */
  milestones: RunOfShowItem[] | null
  onViewTimeline: () => void
}

export function RunOfShow({ event, milestones, onViewTimeline }: RunOfShowProps) {
  const live = useAvailability() === 'live'
  return (
    <section className="org-card org-ed-ros" aria-labelledby="ed-ros-title" data-testid="ed-run-of-show">
      <header className="org-card__head">
        <ClipboardList className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id="ed-ros-title" className="org-card__title">
          Run of Show
        </h2>
        <button type="button" className="org-card__link org-card__link--button" onClick={onViewTimeline} disabled={!live}>
          Today&apos;s timeline <ArrowRight size={16} aria-hidden="true" />
        </button>
      </header>
      {!event ? (
        <EmptyMessage>Select an event to see its run of show.</EmptyMessage>
      ) : (
        <ol className="org-ed-ros__list">
          {(milestones ?? []).map((m) => {
            const Icon = MILESTONE_ICONS[m.state]
            return (
              <li key={m.id} className={`org-ed-ros__item org-ed-ros__item--${m.state}`}>
                <Icon size={20} aria-hidden="true" className="org-ed-ros__mark" />
                <time dateTime={m.plannedAt}>{clock(m.plannedAt, m.timeZone)}</time>
                <span className="org-ed-ros__text">
                  <strong>{m.title}</strong>
                  <span>
                    {m.owner} · {MILESTONE_LABELS[m.state]}
                  </span>
                </span>
              </li>
            )
          })}
          <li className="org-ed-ros__item org-ed-ros__item--anchor" data-testid="ed-ros-start">
            <CalendarClock size={20} aria-hidden="true" className="org-ed-ros__mark" />
            <time dateTime={event.startsAt}>{clock(event.startsAt, event.timeZone)}</time>
            <span className="org-ed-ros__text">
              <strong>Scheduled start</strong>
              <span>From the event record · read-only</span>
            </span>
          </li>
        </ol>
      )}
      {event && milestones === null && (
        <p className="org-ed-pending" data-testid="ed-ros-pending">
          Milestones (handover, arrivals, briefings) appear when event-day coordination is connected.
        </p>
      )}
      {event && milestones !== null && milestones.length === 0 && <p className="org-empty">No milestones planned for this event.</p>}
    </section>
  )
}

/* ------------------------------------------------------- Needs your decision */

interface DecisionsProps {
  event: EventDayRow | null
  items: DecisionItem[]
  canRequest: boolean
  /** The active role may accept or send back checks (readiness.review); otherwise review items only open the record. */
  canReview: boolean
  /** Exception decisions are part of event-day coordination (not connected yet). */
  coordinationLive: boolean
}

export function Decisions({ event, items, canRequest, canReview, coordinationLive }: DecisionsProps) {
  const live = useAvailability() === 'live'
  return (
    <section className="org-card org-ed-decisions" aria-labelledby="ed-decisions-title" data-testid="ed-decisions">
      <header className="org-card__head">
        <TriangleAlert className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id="ed-decisions-title" className="org-card__title">
          Needs Your Decision
          {live && event && (
            <span className="org-ed-count" data-testid="ed-decisions-count">
              {formatCount(items.length)}
            </span>
          )}
        </h2>
        {event?.readiness && (
          <Link className="org-card__link" to={readinessLink(event.readiness.id)}>
            Open readiness <ArrowRight size={16} aria-hidden="true" />
          </Link>
        )}
      </header>
      {!event ? (
        <EmptyMessage>Select an event to see what needs your decision.</EmptyMessage>
      ) : items.length === 0 ? (
        <EmptyMessage>Nothing needs your decision for this event.</EmptyMessage>
      ) : (
        <ul className="org-ed-decisions__list">
          {items.map((item) => {
            const Icon = item.kind === 'review' ? CircleCheck : item.severity === 'high' ? ShieldAlert : TriangleAlert
            const follow = item.kind === 'follow-up'
            const action = follow ? (canRequest ? 'Follow Up' : 'View') : canReview ? 'Review' : 'View'
            return (
              <li key={item.id} className="org-ed-decision" data-testid="ed-decision">
                <span className={`org-ed-decision__icon org-ed-decision__icon--${follow ? item.severity : 'review'}`} aria-hidden="true">
                  <Icon size={20} />
                </span>
                <span className="org-ed-decision__text">
                  <strong>{item.title}</strong>
                  <span>{item.detail}</span>
                </span>
                <Link
                  className="org-ed-decision__action"
                  to={readinessLink(item.readinessId, follow && canRequest, !follow && canReview ? item.checkId : undefined)}
                  aria-label={`${action === 'Follow Up' ? 'Follow up' : action}: ${item.title}`}
                >
                  {action}
                </Link>
              </li>
            )
          })}
        </ul>
      )}
      {live && event && !coordinationLive && (
        <p className="org-ed-pending">Decisions on event-day exceptions appear when event-day coordination is connected.</p>
      )}
    </section>
  )
}

/* -------------------------------------------------------- Event-day checklist */

export function Checklist({ event, venue }: { event: EventDayRow | null; venue: { complete: number; total: number } | null }) {
  const live = useAvailability() === 'live'
  const share = venue ? percent(venue.complete, venue.total) : null
  return (
    <section className="org-card org-ed-checklist" aria-labelledby="ed-checklist-title" data-testid="ed-checklist">
      <header className="org-card__head">
        <ListChecks className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id="ed-checklist-title" className="org-card__title">
          Event-Day Checklist
        </h2>
        {live && share !== null && <span className="org-ed-checklist__pct">{share}% of venue checks accepted</span>}
      </header>
      {!event ? (
        <EmptyMessage>Select an event to see its checklist.</EmptyMessage>
      ) : (
        <>
          {live && share !== null && (
            <span className="org-ed-checklist__bar">
              <span className="org-progress" role="progressbar" aria-label="Venue checks accepted" aria-valuemin={0} aria-valuemax={100} aria-valuenow={share}>
                <span className="org-progress__fill" style={{ width: `${share}%` }} />
              </span>
            </span>
          )}
          <ul className="org-ed-checklist__list">
            {CHECKLIST_SECTIONS.map((section) => {
              const known = section.connected && live && venue
              const done = known && venue.total > 0 && venue.complete === venue.total
              return (
                <li key={section.key} className="org-ed-checklist__row" data-testid={`ed-check-${section.key}`}>
                  {done ? (
                    <CircleCheck size={20} aria-hidden="true" className="org-ed-checklist__mark org-ed-checklist__mark--done" />
                  ) : (
                    <Circle size={20} aria-hidden="true" className="org-ed-checklist__mark" />
                  )}
                  {section.connected && event.readiness ? (
                    <Link to={readinessLink(event.readiness.id)} className="org-ed-checklist__label">
                      {section.label}
                    </Link>
                  ) : (
                    <span className="org-ed-checklist__label">{section.label}</span>
                  )}
                  <span className="org-ed-checklist__value">
                    {known ? (
                      `${formatCount(venue.complete)} / ${formatCount(venue.total)}`
                    ) : (
                      <>
                        <span aria-hidden="true">—</span>
                        <span className="visually-hidden">Not available</span>
                      </>
                    )}
                  </span>
                </li>
              )
            })}
          </ul>
          {live && !event.readiness && (
            <p className="org-ed-pending" data-testid="ed-no-checklist">
              This event&apos;s venue has no readiness checklist yet.
            </p>
          )}
          {live && <p className="org-ed-pending">Staffing, safety, media and post-event items appear when event-day coordination is connected.</p>}
        </>
      )}
    </section>
  )
}

/* ---------------------------------------------------------------- Next event */

export function NextEvent({ event, now, onSelect }: { event: EventDayRow | null; now: Date; onSelect: (eventId: string) => void }) {
  return (
    <section className="org-card org-ed-next" aria-labelledby="ed-next-title" data-testid="ed-next">
      <header className="org-card__head">
        <CalendarClock className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id="ed-next-title" className="org-card__title">
          Next Event
        </h2>
      </header>
      {!event ? (
        <EmptyMessage>No upcoming events after today.</EmptyMessage>
      ) : (
        <button type="button" className="org-ed-next__row" onClick={() => onSelect(event.eventId)} aria-label={`Coordinate ${event.event}`}>
          <span className="org-ed-next__tile" aria-hidden="true">
            <StadiumIcon size={26} />
          </span>
          <span className="org-ed-next__event">
            <strong>{event.event}</strong>
            <span>{event.competition}</span>
          </span>
          <span className="org-ed-next__when">
            <strong>
              {relativeDay(dayOffset(event, now))}, {new Intl.DateTimeFormat('en-US', { timeZone: event.timeZone, month: 'short', day: 'numeric' }).format(new Date(event.startsAt))}
            </strong>
            <span>
              {clock(event.startsAt, event.timeZone)} ({utcOffset(new Date(event.startsAt), event.timeZone)})
            </span>
          </span>
          <span className="org-ed-next__venue">
            <MapPin size={16} aria-hidden="true" />
            <span>
              {event.venue}
              <br />
              {placeLabel(event)}
            </span>
          </span>
          <ChevronRight size={20} aria-hidden="true" />
        </button>
      )}
    </section>
  )
}

/* -------------------------------------------------------- Coordination hub */

interface HubTile {
  key: string
  label: string
  icon: LucideIcon
  tone: string
  /** Where it leads; null = not available in this build. */
  to?: string
  onClick?: () => void
  note: string
}

export function CoordinationHub({ onIncidents, headingRef }: { onIncidents: () => void; headingRef: RefObject<HTMLHeadingElement | null> }) {
  const tiles: HubTile[] = [
    { key: 'chat', label: 'Team Chat', icon: MessagesSquare, tone: 'violet', note: 'Not available in this build' },
    { key: 'comms', label: 'Ops Comms', icon: Megaphone, tone: 'blue', to: organizerPath('communications'), note: 'Opens Communications' },
    { key: 'alerts', label: 'Alerts', icon: Bell, tone: 'yellow', to: organizerPath('action-center'), note: 'Opens the Action Center' },
    { key: 'incidents', label: 'Incident Log', icon: NotebookPen, tone: 'sky', onClick: onIncidents, note: 'Shows the Incidents tab' },
    { key: 'team', label: 'Assigned Team', icon: UsersRound, tone: 'indigo', to: organizerPath('team-access'), note: 'Opens Team & Access' },
  ]
  return (
    <section className="org-card org-ed-hub" aria-labelledby="ed-hub-title" data-testid="ed-hub">
      <header className="org-card__head">
        <UsersRound className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id="ed-hub-title" className="org-card__title" ref={headingRef} tabIndex={-1}>
          Coordination Hub
        </h2>
      </header>
      <ul className="org-ed-hub__tiles">
        {tiles.map((tile) => {
          const Icon = tile.icon
          const body: ReactNode = (
            <>
              <Icon size={26} aria-hidden="true" />
              <span>{tile.label}</span>
            </>
          )
          return (
            <li key={tile.key}>
              {tile.to ? (
                <Link className={`org-ed-hub__tile org-ed-hub__tile--${tile.tone}`} to={tile.to} title={tile.note}>
                  {body}
                </Link>
              ) : (
                <button
                  type="button"
                  className={`org-ed-hub__tile org-ed-hub__tile--${tile.tone}`}
                  onClick={tile.onClick}
                  disabled={!tile.onClick}
                  title={tile.note}
                  aria-describedby={tile.onClick ? undefined : `ed-hub-${tile.key}-note`}
                >
                  {body}
                  {!tile.onClick && (
                    <span id={`ed-hub-${tile.key}-note`} className="visually-hidden">
                      {tile.note}
                    </span>
                  )}
                </button>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}

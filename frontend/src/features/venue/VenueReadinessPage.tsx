import { CircleCheck, ClipboardList, Clock, MessageSquare, RefreshCw, TriangleAlert, type LucideIcon } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useResource } from '../../api/resource'
import { EmptyMessage, LoadError, Metric } from '../organizer/components/DataState'
import { formatAgo, formatLocalDateTime } from '../organizer/format'
import { STATUS_LABELS, statusClass, venueApi, type VenueReadinessData } from './api'
import { ChecklistDrawer } from './ChecklistDrawer'

const LOAD_FAILED = "We couldn't load your venue's readiness. Please try again."

const SUMMARY: { key: keyof VenueReadinessData['summary']; label: string; icon: LucideIcon; tone: string; testId: string }[] = [
  { key: 'total', label: 'Events', icon: ClipboardList, tone: 'blue', testId: 'total' },
  { key: 'ready', label: 'Ready', icon: CircleCheck, tone: 'green', testId: 'ready' },
  { key: 'pendingReview', label: 'Pending Review', icon: Clock, tone: 'orange', testId: 'pending' },
  { key: 'needsAttention', label: 'Needs Attention', icon: TriangleAlert, tone: 'red', testId: 'attention' },
]

function VenueReadinessView({ data, refresh }: { data: VenueReadinessData; refresh: () => Promise<unknown> }) {
  const [params, setParams] = useSearchParams()
  const [announcement, setAnnouncement] = useState('')
  const openId = params.get('event')
  const now = new Date(data.generatedAt)

  const open = (id: string | null) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        if (id) next.set('event', id)
        else next.delete('event')
        return next
      },
      { replace: id === null },
    )

  return (
    <div className="org-overview vn-page" data-testid="venue-readiness-page">
      <section className="org-card vn-hero">
        <div>
          <p className="vn-hero__eyebrow">{data.venue}</p>
          <h1>Venue Readiness</h1>
          <p>The checklists organizers set up for the events you host. Submit evidence for each check; the organizer reviews it.</p>
        </div>
        <p className="vn-hero__fresh">
          Updated {formatLocalDateTime(data.generatedAt, Intl.DateTimeFormat().resolvedOptions().timeZone).time}
          <button type="button" className="org-card__tool" onClick={() => void refresh()} aria-label="Refresh venue readiness">
            <RefreshCw size={18} aria-hidden="true" />
          </button>
        </p>
      </section>

      <p className="visually-hidden" role="status">
        {announcement}
      </p>

      <section className="org-stats org-stats--four" aria-label="Readiness summary">
        {SUMMARY.map(({ key, label, icon: Icon, tone, testId }) => (
          <article key={key} className={`org-stat org-stat--${tone} org-vr-stat`} data-testid={`vn-stat-${testId}`}>
            <span className="org-vr-stat__icon" aria-hidden="true">
              <Icon size={30} strokeWidth={1.9} />
            </span>
            <p className="org-stat__body">
              <strong>
                <Metric value={data.summary[key]} />
              </strong>
              <span>{label}</span>
            </p>
          </article>
        ))}
      </section>

      <div className="vn-layout">
        <section className="org-card vn-events" aria-labelledby="vn-events-title">
          <header className="org-card__head">
            <ClipboardList className="org-card__icon" size={26} aria-hidden="true" />
            <h2 id="vn-events-title" className="org-card__title">
              Your Events
            </h2>
          </header>
          {data.events.length === 0 ? (
            <EmptyMessage>No organizer has set up a readiness checklist for your venue yet.</EmptyMessage>
          ) : (
            <ul className="vn-events__list">
              {data.events.map((e) => {
                const when = formatLocalDateTime(e.startsAt, e.timeZone)
                return (
                  <li key={e.id} className="vn-event" data-testid="vn-event">
                    <div className="vn-event__main">
                      <strong>{e.event}</strong>
                      <span>
                        {e.competition} · {e.organizer}
                      </span>
                      <span>
                        {when.date}, {when.time} · {e.city}
                      </span>
                      {e.issue && (
                        <span className="vn-event__issue">
                          <TriangleAlert size={16} aria-hidden="true" /> {e.issue}
                        </span>
                      )}
                    </div>
                    <div className="vn-event__side">
                      <span className={statusClass(e.status)}>{STATUS_LABELS[e.status]}</span>
                      <span className="vn-event__count">
                        {e.checks ? `${e.checks.complete} of ${e.checks.total} checks complete` : 'No checks yet'}
                        {e.toDo > 0 && ` · ${e.toDo} to do`}
                      </span>
                      <button type="button" className="org-btn org-btn--primary" onClick={() => open(e.id)} aria-label={`Open checklist: ${e.event}`}>
                        Open checklist
                      </button>
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
          {data.eventsTotal > data.events.length && (
            <p className="org-vr-queue__more">
              Showing the first {data.events.length} of {data.eventsTotal} events, soonest first.
            </p>
          )}
        </section>

        <section className="org-card vn-requests" aria-labelledby="vn-requests-title" data-testid="vn-requests">
          <header className="org-card__head">
            <MessageSquare className="org-card__icon" size={26} aria-hidden="true" />
            <h2 id="vn-requests-title" className="org-card__title">
              Update Requests
            </h2>
          </header>
          {data.requests.length === 0 ? (
            <EmptyMessage>No organizer has asked you for an update.</EmptyMessage>
          ) : (
            <ul className="vn-requests__list">
              {data.requests.map((r) => (
                <li key={r.id}>
                  <p className="vn-requests__message">“{r.message}”</p>
                  <p className="vn-requests__meta">
                    {r.organizer} · {r.event} · <time dateTime={r.createdAt}>{formatAgo(r.createdAt, now)}</time>
                  </p>
                  <button type="button" className="org-card__link" onClick={() => open(r.readinessId)}>
                    Open checklist
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <ChecklistDrawer
        readinessId={openId}
        onClose={() => open(null)}
        onSubmitted={async (message) => {
          setAnnouncement(message)
          await refresh()
        }}
      />
    </div>
  )
}

function VenueSkeleton() {
  return (
    <div className="org-overview" aria-busy="true">
      <span role="status" className="visually-hidden">
        Loading venue readiness
      </span>
      <div className="org-skeleton org-skeleton--hero" />
      <div className="org-stats org-stats--four">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="org-skeleton org-skeleton--kpi" />
        ))}
      </div>
      <div className="org-skeleton org-skeleton--card-lg" />
    </div>
  )
}

/** The venue's Readiness page: its events, their checklists and the organizers' requests (backend P12.11). */
export function VenueReadinessPage() {
  useEffect(() => {
    document.title = 'Venue Readiness · Venue · Zoiko Sports'
  }, [])
  const load = useCallback((signal: AbortSignal) => venueApi.readiness(signal), [])
  const state = useResource(load, LOAD_FAILED)
  if (state.status === 'loading') return <VenueSkeleton />
  if (state.status !== 'ready') return <LoadError title="We couldn't load your venue's readiness" message={state.error ?? LOAD_FAILED} onRetry={state.reload} />
  return <VenueReadinessView data={state.data} refresh={() => state.refresh({ quiet: true })} />
}

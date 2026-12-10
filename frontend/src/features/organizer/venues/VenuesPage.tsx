import {
  ArrowRight,
  CalendarDays,
  ChevronRight,
  CircleCheck,
  ClipboardCheck,
  ClipboardPlus,
  Clock,
  Ellipsis,
  FileSearch,
  FileText,
  Globe,
  Layers,
  MapPin,
  RefreshCw,
  ShieldAlert,
  TriangleAlert,
  type LucideIcon,
} from 'lucide-react'
import { useMemo, useRef, useState, type ComponentType, type RefObject } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useAuth } from '../../../auth/AuthContext'
import { hasPermission } from '../../../auth/roles'
import { StadiumIcon } from '../../../components/icons'
import { emptyVenues } from '../api/empty'
import { organizerApi } from '../api/organizerApi'
import type { ReadinessStatus, RegionId, VenueActivityItem, VenueAttentionItem, VenueReadiness, VenueSummary, VenuesData } from '../api/types'
import { useReadinessDetail, useVenues } from '../api/useOrganizerOverview'
import { useAvailability } from '../components/availability'
import { EmptyMessage, Metric, NotConnectedNotice, ResourceView } from '../components/DataState'
import { FieldSelect } from '../components/FieldSelect'
import { Menu } from '../components/Menu'
import { formatCount, formatLocalDateTime, REGION_LABELS, zoneAbbreviation } from '../format'
import { organizerPath } from '../navigation'
import { HeroBanner } from '../overview/HeroBanner'
import { useDocumentTitle, useOrganizerShell } from '../shellContext'
import {
  FRAMEWORK_STAGES,
  isReadinessStatus,
  percent,
  placeLabel,
  READINESS_LABELS,
  READINESS_STATUSES,
  regionGroupTotals,
  venueTone,
} from './readiness'
import { SetUpReadinessDialog, type ReadinessSetupSubmission } from './SetUpReadinessDialog'
import { useAutoRefresh, type RefreshState } from './useAutoRefresh'
import { VenueDrawer } from './VenueDrawer'

type Icon = LucideIcon | ComponentType<{ size?: number; strokeWidth?: number; className?: string }>

const PREVIEW_ROWS = 5
const ATTENTION_PREVIEW = 3

/** The design's four summary figures, in order, for the venues the Competition and Region filters select. */
const SUMMARY_CARDS: { key: keyof VenueSummary; label: string; icon: Icon; tone: string; testId: string }[] = [
  { key: 'totalVenues', label: 'Total Venues', icon: StadiumIcon, tone: 'blue', testId: 'total' },
  { key: 'ready', label: 'Ready', icon: CircleCheck, tone: 'green', testId: 'ready' },
  { key: 'pendingReview', label: 'Pending Review', icon: Clock, tone: 'orange', testId: 'pending' },
  { key: 'needsAttention', label: 'Needs Attention', icon: TriangleAlert, tone: 'red', testId: 'attention' },
]

/** Tab counts come from the same summary as the cards above, so both always agree with the queue. */
const STATUS_COUNT: Record<ReadinessStatus, keyof VenueSummary> = {
  ready: 'ready',
  'pending-review': 'pendingReview',
  'needs-attention': 'needsAttention',
}

const STATUS_ICONS: Record<ReadinessStatus, LucideIcon> = {
  ready: CircleCheck,
  'pending-review': Clock,
  'needs-attention': TriangleAlert,
}

const ACTIVITY_ICONS: Record<VenueActivityItem['kind'], LucideIcon> = {
  completed: CircleCheck,
  'in-progress': Clock,
  scheduled: CalendarDays,
}

const FRAMEWORK_ICONS: Record<(typeof FRAMEWORK_STAGES)[number]['key'], LucideIcon> = {
  planning: CalendarDays,
  evidence: FileText,
  review: FileSearch,
  ready: CircleCheck,
}

/** "Wed, Nov 18" and "2:00 PM EST": a start time as the venue sees it. */
function localWhen(iso: string, timeZone: string) {
  const instant = new Date(iso)
  const date = new Intl.DateTimeFormat('en-US', { timeZone, weekday: 'short', month: 'short', day: 'numeric' }).format(instant)
  return { date, time: formatLocalDateTime(iso, timeZone).time }
}

const itemsLabel = (n: number) => (n === 1 ? '1 item' : `${formatCount(n)} items`)

function SummaryCards({ summary }: { summary: VenueSummary | null }) {
  return (
    <section className="org-stats org-stats--four" aria-label="Venue readiness summary">
      {SUMMARY_CARDS.map(({ key, label, icon: IconComponent, tone, testId }) => (
        <article key={key} className={`org-stat org-stat--${tone} org-vr-stat`} data-testid={`vr-stat-${testId}`}>
          <span className="org-vr-stat__icon" aria-hidden="true">
            <IconComponent size={30} strokeWidth={1.9} />
          </span>
          <p className="org-stat__body">
            <strong>
              <Metric value={summary?.[key]} />
            </strong>
            <span>{label}</span>
          </p>
        </article>
      ))}
    </section>
  )
}

interface QueueProps {
  /** The rows all three filters select, soonest first, as many as the server returns. */
  venues: VenueReadiness[]
  /** How many rows match the filters (more than `venues` when the server capped the queue). */
  venuesTotal: number
  /** The Competition filter's options: every competition in the queue. */
  competitions: { id: string; name: string }[]
  summary: VenueSummary | null
  status: ReadinessStatus | null
  competition: string | null
  region: RegionId | 'all'
  onStatus: (status: ReadinessStatus | null) => void
  onCompetition: (competitionId: string | null) => void
  onRegion: (region: RegionId | 'all') => void
  /** "View all venues": clears the status and competition filters (the region is the workspace's). */
  onViewAll: () => void
  /** Opens a venue's details; `request` focuses the request-an-update form. */
  onOpen: (venue: VenueReadiness, request?: boolean) => void
  /** The active role may ask venues for an update (session permissions, D-045). */
  canRequest: boolean
  /** Opens Set Up Readiness, when the active role may set checklists up (backend P12.12). */
  onSetUp: (() => void) | null
  headingRef: RefObject<HTMLHeadingElement | null>
}

function ReadinessQueue(props: QueueProps) {
  const { venues: rows, venuesTotal, summary, status, competition, region, onStatus, onCompetition, onRegion, onViewAll, onOpen, canRequest, headingRef } = props
  const [expanded, setExpanded] = useState(false)
  const live = useAvailability() === 'live'

  const competitions = useMemo(() => {
    const options = props.competitions.map(({ id, name }) => ({ value: id, label: name }))
    if (competition && !options.some((o) => o.value === competition)) options.push({ value: competition, label: 'Selected competition' })
    return options
  }, [props.competitions, competition])

  const canExpand = rows.length > PREVIEW_ROWS
  const visible = expanded ? rows : rows.slice(0, PREVIEW_ROWS)
  const capped = venuesTotal > rows.length
  // Nothing left to reveal: no status or competition filter, and every row already on screen.
  const showingAll = status === null && competition === null && (expanded || !canExpand) && !capped
  const count = (key: keyof VenueSummary) => (live && summary ? summary[key] : null)

  const tabs: { value: ReadinessStatus | null; label: string; total: number | null }[] = [
    { value: null, label: 'All Venues', total: count('totalVenues') },
    ...READINESS_STATUSES.map((s) => ({ value: s, label: READINESS_LABELS[s], total: count(STATUS_COUNT[s]) })),
  ]

  return (
    <section className="org-card org-vr-queue" aria-labelledby="vr-queue-title" id="vr-queue">
      <header className="org-card__head">
        <StadiumIcon className="org-card__icon" size={28} />
        <h2 id="vr-queue-title" className="org-card__title" ref={headingRef} tabIndex={-1}>
          Venue Readiness Queue
        </h2>
        {expanded && canExpand ? (
          <button type="button" className="org-card__link org-card__link--button" aria-expanded="true" onClick={() => setExpanded(false)}>
            Show fewer <ArrowRight size={18} aria-hidden="true" className="is-up" />
          </button>
        ) : (
          <button
            type="button"
            className="org-card__link org-card__link--button"
            data-testid="vr-view-all"
            disabled={!live || showingAll}
            title={showingAll ? 'All venues are shown' : undefined}
            onClick={() => {
              onViewAll()
              setExpanded(true)
            }}
          >
            View all venues <ArrowRight size={18} aria-hidden="true" />
          </button>
        )}
      </header>

      <div className="org-vr-tabs" role="group" aria-label="Readiness status">
        {tabs.map((tab) => (
          <button
            key={tab.label}
            type="button"
            className="org-vr-tab"
            aria-pressed={status === tab.value}
            onClick={() => onStatus(tab.value)}
            data-testid={`vr-tab-${tab.value ?? 'all'}`}
          >
            {tab.label}
            {tab.total !== null && <span className="org-vr-tab__count"> ({formatCount(tab.total)})</span>}
          </button>
        ))}
      </div>

      <div className="org-vr-filters" role="group" aria-label="Filter venues">
        <FieldSelect
          label="Competition"
          value={competition ?? 'all'}
          options={[{ value: 'all', label: 'All Competitions' }, ...competitions]}
          onChange={(v) => onCompetition(v === 'all' ? null : v)}
        />
        <FieldSelect
          label="Region"
          value={region}
          options={[{ value: 'all', label: 'All Regions' }, ...(Object.keys(REGION_LABELS) as RegionId[]).map((r) => ({ value: r, label: REGION_LABELS[r] }))]}
          onChange={(v) => onRegion(v as RegionId | 'all')}
        />
        <FieldSelect
          label="Status"
          value={status ?? 'all'}
          options={[{ value: 'all', label: 'All Statuses' }, ...READINESS_STATUSES.map((s) => ({ value: s, label: READINESS_LABELS[s] }))]}
          onChange={(v) => onStatus(isReadinessStatus(v) ? v : null)}
        />
      </div>

      {props.competitions.length === 0 ? (
        <div className="org-empty" data-testid="vr-queue-empty">
          <p>No venues share readiness with your events yet.</p>
          {props.onSetUp && (
            <button type="button" className="org-btn org-btn--secondary" onClick={props.onSetUp}>
              <ClipboardPlus size={20} aria-hidden="true" />
              Set Up Readiness
            </button>
          )}
        </div>
      ) : visible.length === 0 ? (
        <div className="org-empty">
          <p>No venues match these filters.</p>
        </div>
      ) : (
        <div className="org-vr-queue__scroll">
          <table className="org-table org-vr-table">
            <caption className="visually-hidden">Venue readiness by event</caption>
            <thead>
              <tr>
                <th scope="col">Venue</th>
                <th scope="col">Event / Competition</th>
                <th scope="col">Location</th>
                <th scope="col">Local Time</th>
                <th scope="col">Readiness Status</th>
                <th scope="col">Evidence</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((v) => {
                const { date, time } = localWhen(v.startsAt, v.timeZone)
                const StatusIcon = STATUS_ICONS[v.status]
                return (
                  <tr key={v.id} data-testid="venue-row">
                    <th scope="row">
                      <span className="org-vr-venue">
                        <span className={`org-vr-tile org-vr-tile--${venueTone(v.venueId)}`} aria-hidden="true">
                          <StadiumIcon size={20} />
                        </span>
                        <button type="button" className="org-table__link" onClick={() => onOpen(v)}>
                          {v.venue}
                        </button>
                      </span>
                    </th>
                    <td className="org-vr-event">
                      <strong>{v.event}</strong>
                      <span>{v.competition}</span>
                    </td>
                    <td>
                      <span className="org-table__country">
                        <MapPin size={17} aria-hidden="true" />
                        {placeLabel(v)}
                      </span>
                    </td>
                    <td className="org-vr-when">
                      <span>{date}</span>
                      <span>{time}</span>
                    </td>
                    <td>
                      <span className={`org-status org-status--vr-${v.status}`}>
                        <StatusIcon size={16} aria-hidden="true" />
                        {READINESS_LABELS[v.status]}
                      </span>
                    </td>
                    <td>
                      <span className="org-vr-evidence">
                        <FileText size={17} aria-hidden="true" />
                        {itemsLabel(v.evidenceItems)}
                      </span>
                    </td>
                    <td className="org-table__go">
                      <Menu
                        label={`Actions for ${v.venue}`}
                        trigger={<Ellipsis size={20} aria-hidden="true" />}
                        triggerClassName="org-card__tool"
                        align="end"
                      >
                        {(close) => (
                          <>
                            <button
                              type="button"
                              role="menuitem"
                              className="org-menu__item"
                              onClick={() => {
                                close()
                                onOpen(v)
                              }}
                            >
                              View readiness
                            </button>
                            {canRequest && (
                              <button
                                type="button"
                                role="menuitem"
                                className="org-menu__item"
                                onClick={() => {
                                  close()
                                  onOpen(v, true)
                                }}
                              >
                                Request an update
                              </button>
                            )}
                          </>
                        )}
                      </Menu>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      {capped && (expanded || !canExpand) && (
        <p className="org-vr-queue__more" data-testid="vr-queue-more">
          Showing the first {formatCount(rows.length)} of {formatCount(venuesTotal)} venues, soonest event first. Choose a competition, region or status to narrow the list.
        </p>
      )}
    </section>
  )
}

function AttentionCard({ items, total, onOpen, onViewAll }: { items: VenueAttentionItem[]; total: number | null; onOpen: (readinessId: string) => void; onViewAll: () => void }) {
  return (
    <section className="org-card org-vr-attention" aria-labelledby="vr-attention-title">
      <header className="org-card__head">
        <TriangleAlert className="org-card__icon" size={28} aria-hidden="true" />
        <h2 id="vr-attention-title" className="org-card__title">
          Needs Attention
        </h2>
        {items.length > 0 && (
          <button type="button" className="org-card__link org-card__link--button" onClick={onViewAll}>
            View all{total !== null && ` ${formatCount(total)}`} <ArrowRight size={18} aria-hidden="true" />
          </button>
        )}
      </header>
      {items.length === 0 ? (
        <EmptyMessage>No venue needs your attention.</EmptyMessage>
      ) : (
        <ul className="org-vr-attention__list">
          {items.slice(0, ATTENTION_PREVIEW).map((item) => {
            const IconComponent = item.severity === 'high' ? ShieldAlert : TriangleAlert
            const body = (
              <>
                <span className={`org-vr-attention__icon org-vr-attention__icon--${item.severity}`} aria-hidden="true">
                  <IconComponent size={22} />
                </span>
                <span className="org-vr-attention__text">
                  <strong>{item.venue}</strong>
                  <span>{item.detail}</span>
                </span>
                <span className={`org-priority org-priority--${item.severity}`}>{item.severity.charAt(0).toUpperCase() + item.severity.slice(1)}</span>
              </>
            )
            return (
              <li key={item.id}>
                {item.readinessId ? (
                  <button type="button" className="org-vr-attention__row" onClick={() => onOpen(item.readinessId as string)} aria-label={`Open ${item.venue}: ${item.detail}`}>
                    {body}
                    <ChevronRight size={20} aria-hidden="true" />
                  </button>
                ) : (
                  <div className="org-vr-attention__row">{body}</div>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

function ActivityCard({ items, onOpen }: { items: VenueActivityItem[]; onOpen: (readinessId: string) => void }) {
  return (
    <section className="org-card org-vr-activity" aria-labelledby="vr-activity-title">
      <header className="org-card__head">
        <CalendarDays className="org-card__icon" size={26} aria-hidden="true" />
        <h2 id="vr-activity-title" className="org-card__title">
          Today&apos;s Venue Activity
        </h2>
        <Link className="org-card__link" to={organizerPath('fixtures')}>
          View calendar <ArrowRight size={18} aria-hidden="true" />
        </Link>
      </header>
      {items.length === 0 ? (
        <EmptyMessage>No venue activity today.</EmptyMessage>
      ) : (
        <ul className="org-list org-vr-activity__list">
          {items.map((item) => {
            const IconComponent = ACTIVITY_ICONS[item.kind]
            const time = new Intl.DateTimeFormat('en-US', { timeZone: item.timeZone, hour: 'numeric', minute: '2-digit' }).format(new Date(item.at))
            const text = (
              <>
                <strong>{item.venue}</strong> — {item.summary}
              </>
            )
            return (
              <li key={item.id} className="org-list__row">
                <IconComponent className={`org-vr-activity__icon org-vr-activity__icon--${item.kind}`} size={22} aria-hidden="true" />
                <span className="org-list__text">
                  {item.readinessId ? (
                    <button type="button" className="org-vr-activity__open" onClick={() => onOpen(item.readinessId as string)}>
                      {text}
                    </button>
                  ) : (
                    text
                  )}
                </span>
                <time className="org-list__meta" dateTime={item.at}>
                  {time} {zoneAbbreviation(new Date(item.at), item.timeZone)}
                </time>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

/** "Updated 10:42 AM" in the viewer's own clock, from the server's generatedAt. */
const clockTime = (iso: string) => new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit' }).format(new Date(iso))

interface StatusLineProps {
  generatedAt: string
  /** "Europe · Riverside Invitational Cup" when filters narrow the page, else null. */
  scope: string | null
  onShowAll: () => void
  refresh: RefreshState
  onRefresh: () => void
}

/** What the figures cover and how fresh they are, with a manual refresh. */
function StatusLine({ generatedAt, scope, onShowAll, refresh, onRefresh }: StatusLineProps) {
  return (
    <div className="org-vr-status" data-testid="vr-status">
      <p className="org-vr-status__scope">
        {scope ? (
          <>
            Showing <strong>{scope}</strong>
            <button type="button" className="org-card__link org-card__link--button" onClick={onShowAll}>
              Show all
            </button>
          </>
        ) : (
          'Showing all venues'
        )}
      </p>
      <p className="org-vr-status__fresh" aria-live="polite">
        <span data-testid="vr-updated">
          {refresh === 'failed'
            ? `Couldn't refresh. Showing data from ${clockTime(generatedAt)}.`
            : refresh === 'refreshing'
              ? 'Updating…'
              : `Updated ${clockTime(generatedAt)}`}
        </span>
        <button type="button" className="org-card__tool" onClick={onRefresh} disabled={refresh === 'refreshing'} aria-label="Refresh venue readiness">
          <RefreshCw size={17} aria-hidden="true" className={refresh === 'refreshing' ? 'is-spinning' : undefined} />
        </button>
      </p>
    </div>
  )
}

type RegionGroupTotal = ReturnType<typeof regionGroupTotals>[number]

function RegionalSnapshot({ groups }: { groups: RegionGroupTotal[] }) {
  const empty = groups.every((g) => g.total === 0)
  return (
    <section className="org-card org-vr-regions" aria-labelledby="vr-regions-title">
      <header className="org-card__head">
        <Globe className="org-card__icon" size={26} aria-hidden="true" />
        <h2 id="vr-regions-title" className="org-card__title">
          Regional Readiness Snapshot
        </h2>
        <Link className="org-card__link" to={organizerPath('reports')}>
          View by region <ArrowRight size={18} aria-hidden="true" />
        </Link>
      </header>
      {empty ? (
        <EmptyMessage>No regional readiness to show yet.</EmptyMessage>
      ) : (
        <ul className="org-vr-regions__list">
          {groups.map((g) => {
            const share = percent(g.ready, g.total)
            return (
              <li key={g.key} className="org-vr-region" data-testid={`vr-region-${g.key}`}>
                <strong>{g.label}</strong>
                <span>{g.total === 0 ? 'No venues' : `${formatCount(g.ready)} / ${formatCount(g.total)} Ready`}</span>
                <span className="org-vr-region__bar">
                  <span
                    className="org-progress"
                    role="progressbar"
                    aria-label={`${g.label} ready`}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={share ?? 0}
                  >
                    <span className="org-progress__fill" style={{ width: `${share ?? 0}%` }} />
                  </span>
                  <span className="org-vr-region__pct">{share === null ? '—' : `${share}%`}</span>
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

function ReadinessFramework() {
  return (
    <section className="org-card org-vr-framework" aria-labelledby="vr-framework-title">
      <header className="org-card__head">
        <Layers className="org-card__icon" size={26} aria-hidden="true" />
        <h2 id="vr-framework-title" className="org-card__title">
          Readiness Framework
        </h2>
      </header>
      <p className="org-vr-framework__intro">Core stages to ensure each venue is event-ready.</p>
      <ol className="org-vr-framework__stages">
        {FRAMEWORK_STAGES.map((stage) => {
          const IconComponent = FRAMEWORK_ICONS[stage.key]
          return (
            <li key={stage.key} className={`org-vr-stage org-vr-stage--${stage.tone}`}>
              <IconComponent size={24} aria-hidden="true" />
              <span>{stage.label}</span>
            </li>
          )
        })}
      </ol>
    </section>
  )
}

interface VenuesViewProps {
  /** The page for the current filters: the server applied them, so it is shown as it comes. */
  data: VenuesData
  /** Fetches the page data again; `quiet` keeps the page on screen if it fails. */
  refresh: (options?: { quiet?: boolean }) => Promise<VenuesData | null>
  status: ReadinessStatus | null
  competition: string | null
}

function VenuesView({ data, refresh, status, competition }: VenuesViewProps) {
  const { region, setRegion } = useOrganizerShell()
  const [params, setParams] = useSearchParams()
  const [announcement, setAnnouncement] = useState('')
  const queueHeading = useRef<HTMLHeadingElement>(null)
  const live = useAvailability() === 'live'
  const { session } = useAuth()
  const canRequest = hasPermission(session, 'readiness.request_update')
  const canReview = hasPermission(session, 'readiness.review')
  const canSetUp = hasPermission(session, 'readiness.setup')
  const { state: refreshState, refreshNow } = useAutoRefresh(refresh, live)

  // The server applies the filters (backend P12.13): Competition and Region scope the cards, tab
  // counts, queue, Needs Attention and today's activity; the regional snapshot follows the
  // competition only, since comparing regions is its point; the status tab narrows the queue alone.
  // ?venue=… opens the details panel, which reads that record's checks when it opens.
  const openId = params.get('venue')
  const detail = useReadinessDetail(openId)
  const open = openId ? (detail.record ?? data.venues.find((v) => v.id === openId) ?? null) : null
  const narrowed = competition !== null || region !== 'all'
  const summary = live ? data.summary : null
  const groups = live ? regionGroupTotals(data.regions) : []
  const competitionName = competition ? (data.competitions.find((c) => c.id === competition)?.name ?? 'Selected competition') : null
  const scope = narrowed ? [region !== 'all' ? REGION_LABELS[region] : null, competitionName].filter(Boolean).join(' · ') : null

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

  // Set Up Readiness (?new=readiness): once the server has the checklist, its details open.
  async function setUp({ input, event }: ReadinessSetupSubmission) {
    const readiness = await organizerApi.setUpReadiness(input)
    update({ new: null, venue: readiness.id, status: null, competition: null }, true)
    setAnnouncement(`Checklist set up for ${event.venue}: ${event.name}, ${input.checks.length} checks.`)
    await refreshNow()
  }

  const showQueue = (changes: Record<string, string | null>) => {
    update(changes)
    document.getElementById('vr-queue')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    queueHeading.current?.focus({ preventScroll: true })
  }

  return (
    <div className="org-overview org-vr" data-testid="venues-page">
      <HeroBanner
        eyebrow="Global Competition Operations / Dashboard 05"
        title="Venues & Readiness"
        subtitle="Coordinate venue readiness, evidence, and operational checks across events and regions."
        art="stadium"
      >
        <button type="button" className="org-btn org-btn--primary" onClick={() => showQueue({ status: 'pending-review' })}>
          <ClipboardCheck size={22} aria-hidden="true" />
          Review Readiness
        </button>
        {canSetUp && (
          <button type="button" className="org-btn org-btn--ghost" onClick={() => update({ new: 'readiness' }, true)}>
            <ClipboardPlus size={22} aria-hidden="true" />
            Set Up Readiness
          </button>
        )}
        <Link className="org-btn org-btn--ghost" to={organizerPath('fixtures')}>
          <CalendarDays size={22} aria-hidden="true" />
          Venue Calendar
        </Link>
      </HeroBanner>

      <NotConnectedNotice />

      <p className="visually-hidden" role="status">
        {announcement}
      </p>

      {live && (
        <StatusLine
          generatedAt={data.generatedAt}
          scope={scope}
          onShowAll={() => {
            update({ competition: null })
            setRegion('all')
          }}
          refresh={refreshState}
          onRefresh={() => void refreshNow()}
        />
      )}

      <SummaryCards summary={summary} />

      <div className="org-vr__layout">
        <div className="org-vr__main">
          <ReadinessQueue
            venues={data.venues}
            venuesTotal={data.venuesTotal}
            competitions={data.competitions}
            summary={summary}
            status={status}
            competition={competition}
            region={region}
            onStatus={(s) => update({ status: s })}
            onCompetition={(c) => update({ competition: c })}
            onRegion={setRegion}
            onViewAll={() => update({ status: null, competition: null })}
            onOpen={(v, request) => update({ venue: v.id, request: request ? '1' : null }, true)}
            canRequest={canRequest}
            onSetUp={canSetUp ? () => update({ new: 'readiness' }, true) : null}
            headingRef={queueHeading}
          />
          <RegionalSnapshot groups={groups} />
        </div>
        <aside className="org-vr__side" aria-label="Attention, activity and framework">
          <AttentionCard
            items={data.attention}
            total={live ? data.attention.length : null}
            onOpen={(id) => update({ venue: id }, true)}
            onViewAll={() => showQueue({ status: 'needs-attention' })}
          />
          <ActivityCard items={data.activity} onOpen={(id) => update({ venue: id }, true)} />
          <ReadinessFramework />
        </aside>
      </div>

      <VenueDrawer
        open={openId !== null && !detail.notFound}
        venue={open}
        checks={detail.loading ? 'loading' : detail.error ? { error: detail.error } : 'ready'}
        onRetryChecks={() => void detail.refresh()}
        focusRequest={params.get('request') === '1'}
        canRequest={canRequest}
        canReview={canReview}
        focusReview={params.get('review')}
        onClose={() => update({ venue: null, request: null, review: null })}
        onRequestUpdate={async (v, message) => {
          await organizerApi.requestReadinessUpdate(v.id, message)
          setAnnouncement(`Update requested from ${v.venue}.`)
          await Promise.all([refreshNow(), detail.refresh({ quiet: true })])
        }}
        onReview={async (v, check, review) => {
          await organizerApi.reviewReadinessCheck(check.id, review)
          setAnnouncement(review.accepted ? `${check.title} accepted.` : `${check.title} sent back to ${v.venue}.`)
          await Promise.all([refreshNow(), detail.refresh({ quiet: true })])
        }}
      />
      <SetUpReadinessDialog open={canSetUp && params.get('new') === 'readiness'} onClose={() => update({ new: null })} onSetUp={setUp} />
    </div>
  )
}

function VenuesSkeleton() {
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
      <div className="org-vr__layout">
        <div className="org-skeleton org-skeleton--card-lg" />
        <div className="org-skeleton org-skeleton--card-lg" />
      </div>
    </div>
  )
}

/** Venues & Readiness — each venue's readiness, evidence and checks across events and regions. */
export function VenuesPage() {
  const { region } = useOrganizerShell()
  const [params] = useSearchParams()
  // What is shown lives in the URL (?status=…, ?competition=…) and the workspace's region; the
  // server applies all three, so the totals always match the rows they describe.
  const statusParam = params.get('status')
  const status = isReadinessStatus(statusParam) ? statusParam : null
  const competition = params.get('competition')
  const state = useVenues({ competition, region, status })
  useDocumentTitle('Venues & Readiness')

  return (
    <ResourceView resource={state} skeleton={<VenuesSkeleton />} errorTitle="We couldn't load venue readiness" empty={emptyVenues}>
      {(data) => <VenuesView data={data} refresh={state.refresh} status={status} competition={competition} />}
    </ResourceView>
  )
}

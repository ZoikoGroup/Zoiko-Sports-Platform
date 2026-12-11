import { ArrowRight, BadgeCheck, CircleCheck, Clock, Download, Ellipsis, Globe, Layers, Mail, MapPin, Plus, RefreshCw, TriangleAlert, UserRound, UsersRound, type LucideIcon } from 'lucide-react'
import { useMemo, useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { StadiumIcon } from '../../../components/icons'
import { emptyVenues } from '../api/empty'
import { organizerApi } from '../api/organizerApi'
import type { OrganizationType, ParticipantsData, ParticipationStatus, RegionId, VenuesData } from '../api/types'
import { MAX_VENUES, useParticipants, useVenues } from '../api/useOrganizerOverview'
import { AvailabilityContext, useAvailability } from '../components/availability'
import { EmptyMessage, Metric, NotConnectedNotice, ResourceView } from '../components/DataState'
import { FieldSelect } from '../components/FieldSelect'
import { Menu } from '../components/Menu'
import { formatAgo, formatCount, REGION_LABELS } from '../format'
import { organizerPath } from '../navigation'
import { HeroBanner } from '../overview/HeroBanner'
import { useDocumentTitle, useOrganizerShell } from '../shellContext'
import { venueTone } from '../venues/readiness'
import { useAutoRefresh, type RefreshState } from '../venues/useAutoRefresh'
import { AddOrganizationDialog, OrganizationDrawer, SendInviteDialog, type CompetitionOption } from './ParticipantDialogs'
import {
  applyFilters,
  countryCount,
  countryLabel,
  distribution,
  fromParticipants,
  isOrganizationType,
  isParticipationStatus,
  ORGANIZATION_TYPES,
  PARTICIPATION_STATUSES,
  REGION_GROUP_LABELS,
  regionDistribution,
  ringStops,
  scopeLabel,
  STATUS_LABELS,
  TYPE_LABELS,
  venueOrganizations,
  type DirectoryOrganization,
} from './participants'

const STATUS_ICONS: Record<ParticipationStatus, LucideIcon> = {
  confirmed: CircleCheck,
  'pending-review': Clock,
  'needs-attention': TriangleAlert,
}

/** Colours of the type and region breakdowns, in order (shared tokens, both themes). */
const SERIES = ['blue', 'violet', 'yellow', 'sky'] as const

const clockTime = (iso: string) => new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit' }).format(new Date(iso))

/* ---------------------------------------------------------------- Figures */

interface Figures {
  total: number | null
  confirmed: number | null
  pending: number | null
  countries: number | null
  /** The total and countries count venues only (participation is not connected). */
  venuesOnly: boolean
}

function SummaryCards({ figures }: { figures: Figures }) {
  const cards: { key: keyof Omit<Figures, 'venuesOnly'>; label: string; icon: LucideIcon; tone: string; testId: string; note?: string }[] = [
    { key: 'total', label: 'Total Organizations', icon: UsersRound, tone: 'violet', testId: 'total', note: 'Venues hosting your events' },
    { key: 'confirmed', label: 'Confirmed Participants', icon: CircleCheck, tone: 'blue', testId: 'confirmed' },
    { key: 'pending', label: 'Pending Reviews', icon: TriangleAlert, tone: 'orange', testId: 'pending' },
    { key: 'countries', label: 'Countries / Regions', icon: Globe, tone: 'green', testId: 'countries', note: 'Venues only' },
  ]
  return (
    <section className="org-stats org-stats--four" aria-label="Participating organizations summary">
      {cards.map(({ key, label, icon: Icon, tone, testId, note }) => (
        <article key={key} className={`org-stat org-stat--${tone} org-vr-stat`} data-testid={`po-stat-${testId}`}>
          <span className="org-vr-stat__icon" aria-hidden="true">
            <Icon size={30} strokeWidth={1.9} />
          </span>
          <p className="org-stat__body">
            <strong>
              <Metric value={figures[key]} />
            </strong>
            <span>{label}</span>
            {note && figures.venuesOnly && figures[key] !== null && <small className="org-ed-stat__note">{note}</small>}
          </p>
        </article>
      ))}
    </section>
  )
}

/* -------------------------------------------------------------- Directory */

interface DirectoryProps {
  rows: DirectoryOrganization[]
  all: DirectoryOrganization[]
  competitions: CompetitionOption[]
  filters: { competition: string | null; type: OrganizationType | null; status: ParticipationStatus | null; region: RegionId | 'all' }
  onFilter: (changes: Record<string, string | null>) => void
  onRegion: (region: RegionId | 'all') => void
  onOpen: (id: string) => void
  participationLive: boolean
}

function Directory({ rows, all, competitions, filters, onFilter, onRegion, onOpen, participationLive }: DirectoryProps) {
  const live = useAvailability() === 'live'
  return (
    <section className="org-card org-po-directory" aria-labelledby="po-directory-title" data-testid="po-directory">
      <header className="org-card__head">
        <UsersRound className="org-card__icon" size={26} aria-hidden="true" />
        <h2 id="po-directory-title" className="org-card__title">
          Organization Directory
        </h2>
        <span className="org-po-export">
          <button type="button" className="org-card__link org-card__link--button" disabled aria-describedby="po-export-note">
            <Download size={17} aria-hidden="true" /> Export Directory
          </button>
          <span id="po-export-note" className="org-ed-switch__note">
            Exports come with Reports &amp; Analytics
          </span>
        </span>
      </header>

      <div className="org-vr-filters org-po-filters" role="group" aria-label="Filter organizations">
        <FieldSelect label="Competition" value={filters.competition ?? 'all'} options={[{ value: 'all', label: 'All Competitions' }, ...competitions.map((c) => ({ value: c.id, label: c.name }))]} onChange={(v) => onFilter({ competition: v === 'all' ? null : v })} />
        <FieldSelect label="Organization type" value={filters.type ?? 'all'} options={[{ value: 'all', label: 'All Types' }, ...ORGANIZATION_TYPES.map((t) => ({ value: t, label: TYPE_LABELS[t] }))]} onChange={(v) => onFilter({ type: isOrganizationType(v) ? v : null })} />
        <FieldSelect
          label="Region"
          value={filters.region}
          options={[{ value: 'all', label: 'All Regions' }, ...(Object.keys(REGION_LABELS) as RegionId[]).map((r) => ({ value: r, label: REGION_LABELS[r] }))]}
          onChange={(v) => onRegion(v as RegionId | 'all')}
        />
        <FieldSelect
          label="Status"
          value={filters.status ?? 'all'}
          options={[{ value: 'all', label: 'All Statuses' }, ...PARTICIPATION_STATUSES.map((s) => ({ value: s, label: STATUS_LABELS[s] }))]}
          onChange={(v) => onFilter({ status: isParticipationStatus(v) ? v : null })}
          disabled={!participationLive}
          note="Participation status appears when participation is connected"
        />
      </div>

      {all.length === 0 ? (
        <EmptyMessage>No participating organizations yet.</EmptyMessage>
      ) : rows.length === 0 ? (
        <div className="org-empty">
          <p>No organizations match these filters.</p>
        </div>
      ) : (
        <div className="org-vr-queue__scroll">
          <table className="org-table org-po-table">
            <caption className="visually-hidden">Participating organizations, by name</caption>
            <thead>
              <tr>
                <th scope="col">Organization</th>
                <th scope="col">Type</th>
                <th scope="col">Competition / Scope</th>
                <th scope="col">Region</th>
                <th scope="col">Primary Contact</th>
                <th scope="col">Status</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((o) => {
                const StatusIcon = o.status ? STATUS_ICONS[o.status] : null
                return (
                  <tr key={o.id} data-testid="po-row">
                    <th scope="row">
                      <span className="org-vr-venue">
                        <span className={`org-vr-tile org-vr-tile--${venueTone(o.id)}`} aria-hidden="true">
                          {o.type === 'venue' ? <StadiumIcon size={20} /> : <UsersRound size={20} />}
                        </span>
                        <span className="org-po-name">
                          <button type="button" className="org-table__link" onClick={() => onOpen(o.id)}>
                            {o.name}
                          </button>
                          <span>
                            {o.registered ? (
                              <>
                                <BadgeCheck size={13} aria-hidden="true" /> Registered
                              </>
                            ) : (
                              'Reference only'
                            )}
                          </span>
                        </span>
                      </span>
                    </th>
                    <td>
                      <span className={`org-po-type org-po-type--${o.type}`}>{TYPE_LABELS[o.type]}</span>
                    </td>
                    <td className="org-po-scope">{scopeLabel(o) ?? <span className="org-po-muted">Not linked yet</span>}</td>
                    <td>
                      <span className="org-table__country">
                        <MapPin size={16} aria-hidden="true" />
                        {countryLabel(o.country) ?? '—'}
                      </span>
                    </td>
                    <td className="org-po-contact">
                      {o.contact ? (
                        <span className="org-po-contact__text">
                          <UserRound size={16} aria-hidden="true" />
                          <span>
                            <strong>{o.contact.name}</strong>
                            <span>{o.contact.email}</span>
                          </span>
                        </span>
                      ) : (
                        <span className="org-po-muted">
                          <span aria-hidden="true">—</span>
                          <span className="visually-hidden">Not shared</span>
                        </span>
                      )}
                    </td>
                    <td>
                      {o.status && StatusIcon ? (
                        <span className={`org-status org-po-status--${o.status}`}>
                          <StatusIcon size={15} aria-hidden="true" />
                          {STATUS_LABELS[o.status]}
                        </span>
                      ) : (
                        <span className="org-po-muted" data-testid="po-status-unknown">
                          <span aria-hidden="true">—</span>
                          <span className="visually-hidden">Not available</span>
                        </span>
                      )}
                    </td>
                    <td className="org-table__go">
                      <Menu label={`Actions for ${o.name}`} trigger={<Ellipsis size={20} aria-hidden="true" />} triggerClassName="org-card__tool" align="end">
                        {(close) => (
                          <>
                            <button
                              type="button"
                              role="menuitem"
                              className="org-menu__item"
                              onClick={() => {
                                close()
                                onOpen(o.id)
                              }}
                            >
                              View details
                            </button>
                            {o.type === 'venue' && o.hosted.length > 0 && (
                              <>
                                <Link role="menuitem" className="org-menu__item" to={`${organizerPath('venues')}?venue=${encodeURIComponent(o.hosted[0].id)}`} onClick={close}>
                                  View venue readiness
                                </Link>
                                <Link role="menuitem" className="org-menu__item" to={`${organizerPath('event-day')}?event=${encodeURIComponent(o.hosted[0].eventId)}`} onClick={close}>
                                  Coordinate its next event
                                </Link>
                              </>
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
      {live && !participationLive && (
        <p className="org-ed-source" data-testid="po-source">
          Venues hosting your events are listed now. Clubs, federations and partners, participation status and contacts appear when participation is connected.
        </p>
      )}
    </section>
  )
}

/* ------------------------------------------------------------- Side cards */

/** Live only when the participation data is; otherwise their empty messages say what is missing. */
function Participation({ live, children }: { live: boolean; children: ReactNode }) {
  return <AvailabilityContext.Provider value={live ? 'live' : 'unavailable'}>{children}</AvailabilityContext.Provider>
}

const STATUS_TONES: Record<ParticipationStatus, string> = { confirmed: 'blue', 'pending-review': 'yellow', 'needs-attention': 'red' }

function RegistrationStatus({ rows }: { rows: DirectoryOrganization[] | null }) {
  const dist = rows ? distribution(PARTICIPATION_STATUSES, (s) => rows.filter((o) => o.status === s).length) : null
  const stops = dist ? ringStops(dist.items.map((i) => ({ color: `var(--po-${STATUS_TONES[i.key]})`, count: i.count }))) : null
  return (
    <section className="org-card org-po-status" aria-labelledby="po-status-title" data-testid="po-registration">
      <header className="org-card__head">
        <Layers className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id="po-status-title" className="org-card__title">
          Registration Status
        </h2>
      </header>
      <div className="org-po-status__body">
        <div className="org-po-ring" style={stops ? { background: `conic-gradient(${stops})` } : undefined} role="img" aria-label={dist ? `${dist.total} organizations by registration status` : 'Registration status not available'}>
          <span className="org-po-ring__hole">
            <strong>{dist ? formatCount(dist.total) : '—'}</strong>
            <span>Organizations</span>
          </span>
        </div>
        <ul className="org-po-legend">
          {PARTICIPATION_STATUSES.map((s) => {
            const item = dist?.items.find((i) => i.key === s)
            return (
              <li key={s}>
                <span className={`org-po-dot org-po-dot--${STATUS_TONES[s]}`} aria-hidden="true" />
                <span className="org-po-legend__label">{STATUS_LABELS[s]}</span>
                <strong>{item ? formatCount(item.count) : '—'}</strong>
                <span className="org-po-legend__pct">{item && item.share !== null ? `${item.share}%` : '—'}</span>
              </li>
            )
          })}
        </ul>
      </div>
      {!rows && <p className="org-ed-pending">Registration status appears when participation is connected.</p>}
    </section>
  )
}

function Reviews({ data }: { data: ParticipantsData | null }) {
  const items = data?.reviews ?? []
  return (
    <section className="org-card org-po-reviews" aria-labelledby="po-reviews-title" data-testid="po-reviews">
      <header className="org-card__head">
        <TriangleAlert className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id="po-reviews-title" className="org-card__title">
          Organizations Requiring Review
          {data && <span className="org-ed-count">{formatCount(items.length)}</span>}
        </h2>
      </header>
      {items.length === 0 ? (
        <EmptyMessage unavailable="Registration reviews appear when participation is connected.">No organization needs a review.</EmptyMessage>
      ) : (
        <ul className="org-ed-decisions__list">
          {items.map((r) => (
            <li key={r.id} className="org-ed-decision">
              <span className="org-ed-decision__icon org-ed-decision__icon--review" aria-hidden="true">
                <UsersRound size={20} />
              </span>
              <span className="org-ed-decision__text">
                <strong>{r.organization}</strong>
                <span>{r.reason}</span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function RecentActivity({ data }: { data: ParticipantsData | null }) {
  const items = data?.activity ?? []
  return (
    <section className="org-card org-po-activity" aria-labelledby="po-activity-title" data-testid="po-activity">
      <header className="org-card__head">
        <Clock className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id="po-activity-title" className="org-card__title">
          Recent Organization Activity
        </h2>
      </header>
      {items.length === 0 ? (
        <EmptyMessage unavailable="Activity from participating organizations appears when participation is connected.">No recent activity.</EmptyMessage>
      ) : (
        <ul className="org-list org-ed-plain-list">
          {items.map((a) => (
            <li key={a.id} className="org-list__row">
              <span className="org-list__text">
                <strong>{a.organization}</strong> {a.summary}
              </span>
              <time className="org-list__meta" dateTime={a.at}>
                {formatAgo(a.at)}
              </time>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

interface BreakdownRow {
  key: string
  label: string
  count: number | null
  share: number | null
}

/** A labelled breakdown with counts, shares and one stacked bar (only when every count is known). */
function Breakdown({ id, title, icon: Icon, rows, note, testId }: { id: string; title: string; icon: LucideIcon; rows: BreakdownRow[]; note: string | null; testId: string }) {
  const complete = rows.every((r) => r.count !== null) && rows.some((r) => (r.count ?? 0) > 0)
  return (
    <section className="org-card org-po-breakdown" aria-labelledby={id} data-testid={testId}>
      <header className="org-card__head">
        <Icon className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id={id} className="org-card__title">
          {title}
        </h2>
      </header>
      <div className="org-po-breakdown__body">
        <ul className="org-po-legend org-po-legend--table">
          {rows.map((r, index) => (
            <li key={r.key} data-testid={`${testId}-${r.key}`}>
              <span className={`org-po-dot org-po-dot--${SERIES[index % SERIES.length]}`} aria-hidden="true" />
              <span className="org-po-legend__label">{r.label}</span>
              <strong>
                <Metric value={r.count} />
              </strong>
              <span className="org-po-legend__pct">{r.share !== null && complete ? `${r.share}%` : '—'}</span>
            </li>
          ))}
        </ul>
        {complete ? (
          <div className="org-po-bar" role="img" aria-label={`${title}: ${rows.map((r) => `${r.label} ${r.share ?? 0}%`).join(', ')}`}>
            {rows
              .filter((r) => (r.share ?? 0) > 0)
              .map((r) => (
                <span key={r.key} className={`org-po-bar__part org-po-bar__part--${SERIES[rows.indexOf(r) % SERIES.length]}`} style={{ flexGrow: r.share ?? 0 }}>
                  {(r.share ?? 0) >= 8 ? `${r.share}%` : ''}
                </span>
              ))}
          </div>
        ) : (
          <p className="org-po-bar org-po-bar--empty">No complete breakdown yet</p>
        )}
      </div>
      {note && <p className="org-ed-pending">{note}</p>}
    </section>
  )
}

/* ------------------------------------------------------------------- Page */

interface ViewProps {
  venues: VenuesData
  refresh: (options?: { quiet?: boolean }) => Promise<VenuesData | null>
  /** The participation data, or null while it is not connected (backend P5, P12.3). */
  participation: ParticipantsData | null
}

function StatusLine({ generatedAt, refresh, onRefresh }: { generatedAt: string; refresh: RefreshState; onRefresh: () => void }) {
  return (
    <div className="org-vr-status" data-testid="po-status">
      <p className="org-vr-status__scope">Participating organizations across your competitions</p>
      <p className="org-vr-status__fresh" aria-live="polite">
        <span data-testid="po-updated">
          {refresh === 'failed' ? `Couldn't refresh. Showing data from ${clockTime(generatedAt)}.` : refresh === 'refreshing' ? 'Updating…' : `Updated ${clockTime(generatedAt)}`}
        </span>
        <button type="button" className="org-card__tool" onClick={onRefresh} disabled={refresh === 'refreshing'} aria-label="Refresh participating organizations">
          <RefreshCw size={17} aria-hidden="true" className={refresh === 'refreshing' ? 'is-spinning' : undefined} />
        </button>
      </p>
    </div>
  )
}

function ParticipantsView({ venues, refresh, participation }: ViewProps) {
  const live = useAvailability() === 'live'
  const { region, setRegion } = useOrganizerShell()
  const [params, setParams] = useSearchParams()
  const [dialog, setDialog] = useState<'add' | 'invite' | null>(null)
  const [announcement, setAnnouncement] = useState('')
  const { state: refreshState, refreshNow } = useAutoRefresh(refresh, live)
  const participationLive = participation !== null

  const all = useMemo(() => (participation ? fromParticipants(participation.organizations) : venueOrganizations(venues.venues)), [participation, venues.venues])
  const competitions = useMemo(
    () =>
      [...new Map(all.flatMap((o) => o.competitions).map((c) => [c.id, c.name]))].map(([id, name]) => ({ id, name })).sort((a, b) => a.name.localeCompare(b.name)),
    [all],
  )
  const typeParam = params.get('type')
  const statusParam = params.get('status')
  const filters = {
    competition: params.get('competition'),
    type: isOrganizationType(typeParam) ? typeParam : null,
    status: participationLive && isParticipationStatus(statusParam) ? statusParam : null,
    region,
  }
  const rows = applyFilters(all, filters)
  const open = all.find((o) => o.id === params.get('org')) ?? null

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

  const figures: Figures = {
    total: live ? all.length : null,
    confirmed: participationLive ? all.filter((o) => o.status === 'confirmed').length : null,
    pending: participationLive ? all.filter((o) => o.status === 'pending-review').length : null,
    countries: live ? countryCount(all) : null,
    venuesOnly: !participationLive,
  }

  const types = distribution(ORGANIZATION_TYPES, (t) => all.filter((o) => o.type === t).length)
  const typeRows: BreakdownRow[] = types.items.map((item) => ({
    key: item.key,
    label: TYPE_LABELS[item.key],
    count: live && (participationLive || item.key === 'venue') ? item.count : null,
    share: item.share,
  }))
  const regions = regionDistribution(all)
  const regionRows: BreakdownRow[] = regions.items.map((item) => ({ key: item.key, label: REGION_GROUP_LABELS[item.key], count: live ? item.count : null, share: item.share }))

  return (
    <div className="org-overview org-vr org-ed org-po" data-testid="participants-page">
      <HeroBanner
        eyebrow="Global Competition Operations / Dashboard 07"
        title="Participating Organizations"
        subtitle="Manage and coordinate participating clubs, teams, federations, and partners across competitions and regions."
        art="stadium"
      >
        <button type="button" className="org-btn org-btn--primary" onClick={() => setDialog('add')}>
          <Plus size={22} aria-hidden="true" />
          Add Organization
        </button>
        <button type="button" className="org-btn org-btn--ghost" onClick={() => setDialog('invite')}>
          <Mail size={22} aria-hidden="true" />
          Send Invite
        </button>
      </HeroBanner>

      <NotConnectedNotice />
      {live && !participationLive && (
        <p className="org-banner org-banner--info" role="status" data-testid="po-partial">
          <StadiumIcon size={20} />
          <span>
            <strong>Venues hosting your events are live.</strong> Clubs, federations and partners, participation status, contacts, reviews and their activity appear when participation is connected.
          </span>
        </p>
      )}
      <p className="visually-hidden" role="status">
        {announcement}
      </p>

      {live && <StatusLine generatedAt={participation?.generatedAt ?? venues.generatedAt} refresh={refreshState} onRefresh={() => void refreshNow()} />}

      <SummaryCards figures={figures} />

      <div className="org-po__layout">
        <div className="org-po__main">
          <Directory
            rows={rows}
            all={all}
            competitions={competitions}
            filters={filters}
            onFilter={(changes) => update(changes)}
            onRegion={setRegion}
            onOpen={(id) => update({ org: id }, true)}
            participationLive={participationLive}
          />
        </div>
        <aside className="org-po__side" aria-label="Registration status, reviews and activity">
          <Participation live={live && participationLive}>
            <RegistrationStatus rows={participationLive ? all : null} />
            <Reviews data={participation} />
            <RecentActivity data={participation} />
          </Participation>
        </aside>
      </div>

      <div className="org-po__breakdowns">
        <Breakdown
          id="po-types-title"
          title="Organization Types"
          icon={Layers}
          rows={typeRows}
          testId="po-types"
          note={live && !participationLive ? 'Only venues are known now; clubs, federations and partners appear when participation is connected.' : null}
        />
        <Breakdown
          id="po-regions-title"
          title="Regional Distribution"
          icon={MapPin}
          rows={regionRows}
          testId="po-regions"
          note={live && !participationLive ? 'Venues hosting your events, by region.' : null}
        />
      </div>

      <p className="org-ed-footnote">
        Looking for a venue&apos;s checks? <Link to={organizerPath('venues')}>Open Venues &amp; Readiness <ArrowRight size={14} aria-hidden="true" /></Link>
      </p>

      <AddOrganizationDialog
        open={dialog === 'add'}
        competitions={competitions}
        onClose={() => setDialog(null)}
        onAdd={async (input) => {
          await organizerApi.addParticipantOrganization(input)
          setDialog(null)
          setAnnouncement(`${input.name} was added.`)
          await refreshNow()
        }}
      />
      <SendInviteDialog
        open={dialog === 'invite'}
        competitions={competitions}
        onClose={() => setDialog(null)}
        onInvite={async (input) => {
          await organizerApi.inviteParticipant(input)
          setDialog(null)
          setAnnouncement(`Invitation sent to ${input.email}.`)
          await refreshNow()
        }}
      />
      <OrganizationDrawer organization={open} onClose={() => update({ org: null })} />
    </div>
  )
}

function ParticipantsSkeleton() {
  return (
    <div className="org-overview" aria-busy="true">
      <span role="status" className="visually-hidden">
        Loading participating organizations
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

/**
 * Participating Organizations: the organizations taking part in the organizer's competitions.
 * Venues hosting the organizer's events are live (backend P12.1); clubs, federations, partners,
 * participation status, contacts and reviews arrive with participation (backend P5, P12.3).
 */
export function ParticipantsPage() {
  const venues = useVenues({ limit: MAX_VENUES })
  const participants = useParticipants()
  useDocumentTitle('Participating Organizations')
  const participation = participants.status === 'ready' ? participants.data : null

  return (
    <ResourceView resource={venues} skeleton={<ParticipantsSkeleton />} errorTitle="We couldn't load participating organizations" empty={emptyVenues}>
      {(data) => <ParticipantsView venues={data} refresh={venues.refresh} participation={participation} />}
    </ResourceView>
  )
}

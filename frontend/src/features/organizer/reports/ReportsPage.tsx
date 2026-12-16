import {
  Activity,
  ArrowRight,
  CalendarDays,
  ChartColumn,
  ChartColumnIncreasing,
  ChevronDown,
  ClipboardList,
  Clock3,
  Download,
  FileText,
  Funnel,
  Globe,
  ShieldCheck,
  TrendingDown,
  TrendingUp,
  Users,
  UsersRound,
  type LucideIcon,
} from 'lucide-react'
import { useEffect, useId, useMemo, useRef, useState, type RefObject } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { emptyReports } from '../api/empty'
import { organizerApi } from '../api/organizerApi'
import type { CompetitionOption, RegionId, ReportFigure, ReportInsight, ReportKind, ReportsData, ReportsFilters, SavedReport } from '../api/types'
import { useCompetitionOptions, useReports } from '../api/useOrganizerOverview'
import { useAvailability } from '../components/availability'
import { EmptyMessage, Metric, NotConnectedNotice, ResourceView } from '../components/DataState'
import { FieldSelect } from '../components/FieldSelect'
import { REGION_PINS, WORLD_DOTS_PATH, WORLD_DOT_STEP, WORLD_VIEWBOX } from '../components/worldMap'
import { formatCount, REGION_LABELS } from '../format'
import { useOrganizerIdentity } from '../layout/useWorkspaceSwitch'
import { organizerPath } from '../navigation'
import { HeroBanner } from '../overview/HeroBanner'
import { useDocumentTitle, useOrganizerShell } from '../shellContext'
import { CreateReportDialog, ExportReportDialog } from './ReportDialogs'
import {
  defaultPeriod,
  formatChange,
  formatPeriod,
  localToday,
  monthLabel,
  monthSpan,
  periodDays,
  periodError,
  readFilters,
  REGION_CODES,
  regionScope,
  REPORT_KIND_LABELS,
  shiftDate,
} from './reports'

/** "… when Reports & Analytics is connected." */
const WHEN_CONNECTED = 'when Reports & Analytics is connected.'

/* ---------------------------------------------------------------- Filters */

/** The reporting period: a field that opens two date inputs. */
function PeriodField({ from, to, onChange, error }: { from: string; to: string; onChange: (from: string, to: string) => void; error: string | null }) {
  const id = useId()
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const today = localToday()

  useEffect(() => {
    if (!open) return
    const onPointer = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false)
        button.current?.focus()
      }
    }
    document.addEventListener('pointerdown', onPointer)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('pointerdown', onPointer)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const presets = [
    { label: 'Last 30 days', from: shiftDate(today, { days: -29 }) },
    { label: 'Last 90 days', from: shiftDate(today, { days: -89 }) },
    { label: 'This year', from: `${today.slice(0, 4)}-01-01` },
  ]

  return (
    <div className="org-rp-period" ref={root}>
      <button
        ref={button}
        type="button"
        className={`org-rp-period__button${error ? ' is-invalid' : ''}`}
        aria-expanded={open}
        aria-controls={`${id}-panel`}
        aria-label={`Date range: ${error ? error : formatPeriod(from, to)}`}
        onClick={() => setOpen((v) => !v)}
      >
        <CalendarDays size={19} aria-hidden="true" />
        <span>{error ? 'Choose dates' : formatPeriod(from, to)}</span>
        <ChevronDown size={18} aria-hidden="true" />
      </button>
      {open && (
        <div id={`${id}-panel`} className="org-rp-period__panel" role="group" aria-label="Date range">
          <div className="org-rp-period__dates">
            <label>
              From
              <input type="date" value={from} max={today} onChange={(e) => onChange(e.target.value, to)} />
            </label>
            <label>
              To
              <input type="date" value={to} max={today} onChange={(e) => onChange(from, e.target.value)} />
            </label>
          </div>
          <div className="org-rp-period__presets">
            {presets.map((p) => (
              <button
                key={p.label}
                type="button"
                className="org-rp-period__preset"
                onClick={() => {
                  onChange(p.from, today)
                  setOpen(false)
                  button.current?.focus()
                }}
              >
                {p.label}
              </button>
            ))}
          </div>
          {error && (
            <p className="org-form__error" role="alert">
              {error}
            </p>
          )}
        </div>
      )}
    </div>
  )
}

interface FilterBarProps {
  applied: ReportsFilters
  competitions: CompetitionOption[]
  competitionsNote: string | null
  onApply: (filters: ReportsFilters) => void
  onReset: () => void
}

/** Competition, region and period; nothing changes until "Apply Filters". */
function FilterBar({ applied, competitions, competitionsNote, onApply, onReset }: FilterBarProps) {
  const [pending, setPending] = useState(applied)
  const error = periodError(pending.from, pending.to)
  const known = pending.competition === null || competitions.some((c) => c.id === pending.competition)
  return (
    <section className="org-card org-rp-filters" aria-label="Report filters" data-testid="rp-filters">
      <label className="org-rp-filters__field">
        <span className="org-rp-filters__label">Competition</span>
        <FieldSelect
          label="Competition"
          value={known ? (pending.competition ?? 'all') : 'all'}
          options={[{ value: 'all', label: 'All Competitions' }, ...competitions.map((c) => ({ value: c.id, label: c.name }))]}
          onChange={(v) => setPending({ ...pending, competition: v === 'all' ? null : v })}
          disabled={competitionsNote !== null}
          note={competitionsNote ?? undefined}
        />
      </label>
      <label className="org-rp-filters__field">
        <span className="org-rp-filters__label">Region</span>
        <FieldSelect
          label="Region"
          value={pending.region}
          options={[{ value: 'all', label: 'All Regions' }, ...(Object.keys(REGION_LABELS) as RegionId[]).map((r) => ({ value: r, label: REGION_LABELS[r] }))]}
          onChange={(v) => setPending({ ...pending, region: v as RegionId | 'all' })}
        />
      </label>
      <div className="org-rp-filters__field">
        <span className="org-rp-filters__label" aria-hidden="true">
          Date Range
        </span>
        <PeriodField from={pending.from} to={pending.to} error={error} onChange={(from, to) => setPending({ ...pending, from, to })} />
      </div>
      <div className="org-rp-filters__actions">
        <button type="button" className="org-btn org-btn--apply" disabled={error !== null} onClick={() => onApply({ ...pending, competition: known ? pending.competition : null })}>
          <Funnel size={19} aria-hidden="true" />
          Apply Filters
        </button>
        <button type="button" className="org-btn org-btn--reset" onClick={onReset}>
          Reset
        </button>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ KPIs */

interface KpiSpec {
  key: keyof ReportsData['kpis']
  label: string
  icon: LucideIcon
  tone: 'violet' | 'blue' | 'yellow' | 'plum'
  /** Rates read as a percentage and change in percentage points. */
  rate?: boolean
}

const KPIS: KpiSpec[] = [
  { key: 'eventsDelivered', label: 'Events Delivered', icon: CalendarDays, tone: 'violet' },
  { key: 'checkIns', label: 'Participant Check-ins', icon: Users, tone: 'blue' },
  { key: 'onTimeStarts', label: 'On-Time Starts', icon: Clock3, tone: 'yellow', rate: true },
  { key: 'organizations', label: 'Participating Organizations', icon: UsersRound, tone: 'plum' },
]

function Kpi({ spec, figure }: { spec: KpiSpec; figure: ReportFigure | null }) {
  const Icon = spec.icon
  const value = figure?.value ?? null
  const change = value === null ? null : (figure?.change ?? null)
  const Trend = change !== null && change < 0 ? TrendingDown : TrendingUp
  return (
    <article className={`org-rp-kpi org-rp-kpi--${spec.tone}`} data-testid={`rp-kpi-${spec.key}`}>
      <span className="org-rp-kpi__icon" aria-hidden="true">
        <Icon size={30} strokeWidth={1.9} />
      </span>
      <p className="org-rp-kpi__body">
        <strong className="org-rp-kpi__value">{value !== null && spec.rate ? `${formatCount(value)}%` : <Metric value={value} />}</strong>
        <span className="org-rp-kpi__label">{spec.label}</span>
      </p>
      {change !== null && (
        <p className={`org-rp-kpi__change${change < 0 ? ' is-down' : ''}`}>
          <span className="org-rp-kpi__chip">
            <Trend size={14} aria-hidden="true" />
            {formatChange(change, spec.rate ? 'pp' : '%')}
          </span>
          <span className="org-rp-kpi__vs">vs. prior period</span>
        </p>
      )}
    </article>
  )
}

/* ----------------------------------------------------------- Trend chart */

type TrendMeasure = 'events' | 'checkIns'

const MEASURES: Record<TrendMeasure, { option: string; series: string; subtitle: string }> = {
  events: { option: 'Monthly events', series: 'Events delivered', subtitle: 'Events delivered by month' },
  checkIns: { option: 'Monthly check-ins', series: 'Participant check-ins', subtitle: 'Participant check-ins by month' },
}

function niceStep(raw: number) {
  const power = 10 ** Math.floor(Math.log10(Math.max(raw, 1e-9)))
  const n = raw / power
  return Math.max(1, (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * power)
}

/** A line chart of whole-number counts per month, values labelled above each point. */
function TrendChart({ points, series }: { points: { month: string; value: number }[]; series: string }) {
  const gradient = useId()
  const W = 560
  const H = 220
  const left = 40
  const right = 18
  const top = 30
  const bottom = 30
  const values = points.map((p) => p.value)
  let lo = Math.min(...values)
  let hi = Math.max(...values)
  if (lo === hi) {
    lo = Math.max(0, lo - 2)
    hi += 2
  }
  const step = niceStep((hi - lo) / 3)
  const y0 = Math.floor(lo / step) * step
  const y1 = Math.max(y0 + step, Math.ceil(hi / step) * step)
  const ticks: number[] = []
  for (let t = y0; t <= y1 + step / 2; t += step) ticks.push(t)
  const x = (i: number) => (points.length === 1 ? (left + W - right) / 2 : left + 14 + (i * (W - left - right - 28)) / (points.length - 1))
  const y = (v: number) => top + ((y1 - v) / (y1 - y0)) * (H - top - bottom)
  const line = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(p.value).toFixed(1)}`).join(' ')
  const area = `${line} L${x(points.length - 1).toFixed(1)} ${H - bottom} L${x(0).toFixed(1)} ${H - bottom} Z`

  return (
    <>
      <svg className="org-rp-chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${series} by month: ${points.map((p) => `${monthLabel(p.month)} ${formatCount(p.value)}`).join(', ')}`}>
        <defs>
          <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" className="org-rp-chart__fill-top" />
            <stop offset="1" className="org-rp-chart__fill-bottom" />
          </linearGradient>
        </defs>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={left} x2={W - right} y1={y(t)} y2={y(t)} className="org-rp-chart__grid" />
            <text x={left - 10} y={y(t)} className="org-rp-chart__tick" textAnchor="end" dominantBaseline="middle">
              {formatCount(t)}
            </text>
          </g>
        ))}
        {points.length > 1 && <path d={area} fill={`url(#${gradient})`} />}
        <path d={line} className="org-rp-chart__line" />
        {points.map((p, i) => {
          const label = formatCount(p.value)
          const width = 14 + label.length * 8.5
          return (
            <g key={p.month}>
              <circle cx={x(i)} cy={y(p.value)} r="5.5" className="org-rp-chart__point" />
              <rect x={x(i) - width / 2} y={y(p.value) - 34} width={width} height="22" rx="5" className="org-rp-chart__bubble" />
              <text x={x(i)} y={y(p.value) - 23} className="org-rp-chart__value" textAnchor="middle" dominantBaseline="middle">
                {label}
              </text>
              <text x={x(i)} y={H - 8} className="org-rp-chart__tick" textAnchor="middle">
                {monthLabel(p.month)}
              </text>
            </g>
          )
        })}
      </svg>
      <p className="org-rp-chart__legend">
        <span className="org-rp-chart__swatch" aria-hidden="true" />
        {series}
      </p>
    </>
  )
}

function PerformanceTrend({ trend }: { trend: ReportsData['trend'] }) {
  const [measure, setMeasure] = useState<TrendMeasure>('events')
  const points = trend.flatMap((t) => (t[measure] === null ? [] : [{ month: t.month, value: t[measure] as number }]))
  const spec = MEASURES[measure]
  return (
    <section className="org-card org-rp-trend" aria-labelledby="rp-trend-title" data-testid="rp-trend">
      <header className="org-card__head org-rp-trend__head">
        <ChartColumn className="org-card__icon" size={24} aria-hidden="true" />
        <div className="org-rp-trend__titles">
          <h2 id="rp-trend-title" className="org-card__title">
            Performance Trend
          </h2>
          <p className="org-rp-card__sub">
            {spec.subtitle}
            {points.length > 0 && ` · ${monthSpan(points[0].month, points[points.length - 1].month)}`}
          </p>
        </div>
        <FieldSelect
          label="Trend measure"
          value={measure}
          options={(Object.keys(MEASURES) as TrendMeasure[]).map((m) => ({ value: m, label: MEASURES[m].option }))}
          onChange={(v) => setMeasure(v as TrendMeasure)}
        />
      </header>
      {points.length > 0 ? (
        <div className="org-rp-trend__chart">
          <TrendChart points={points} series={spec.series} />
        </div>
      ) : (
        <div className="org-rp-placeholder" data-testid="rp-trend-empty">
          <ChartColumnIncreasing size={30} aria-hidden="true" />
          <EmptyMessage className="org-rp-placeholder__text" unavailable={`The monthly trend appears ${WHEN_CONNECTED}`}>
            No {spec.series.toLowerCase()} in this period.
          </EmptyMessage>
        </div>
      )}
    </section>
  )
}

/* -------------------------------------------------------- Region and map */

const PIN_KEY: Record<RegionId, keyof typeof REGION_PINS> = {
  'north-america': 'northAmerica',
  'south-america': 'southAmerica',
  europe: 'europe',
  africa: 'africa',
  asia: 'asia',
  oceania: 'oceania',
}

function RegionParticipation({ regions, focus }: { regions: ReportsData['regions']; focus: RegionId | 'all' }) {
  const shown = regions.filter((r) => r.share > 0)
  return (
    <section className="org-card org-rp-regions" aria-labelledby="rp-regions-title" data-testid="rp-regions">
      <header className="org-card__head">
        <Globe className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id="rp-regions-title" className="org-card__title">
          Participation by Region
        </h2>
        <Link className="org-card__link org-rp-link" to={organizerPath('participants')}>
          View Details <ArrowRight size={16} aria-hidden="true" />
        </Link>
      </header>
      <svg
        className="org-rp-map"
        viewBox={`0 0 ${WORLD_VIEWBOX.width} ${WORLD_VIEWBOX.height}`}
        role="img"
        aria-label={shown.length ? `Share of participation by region: ${shown.map((r) => `${REGION_LABELS[r.region]} ${r.share}%`).join(', ')}` : 'World map; no participation by region to show'}
      >
        <path d={WORLD_DOTS_PATH} className="org-rp-map__dots" strokeWidth={WORLD_DOT_STEP * 0.66} />
        {shown.map((r) => {
          const [px, py] = REGION_PINS[PIN_KEY[r.region]]
          const dim = focus !== 'all' && focus !== r.region
          return (
            <g key={r.region} transform={`translate(${px} ${py})`} className={`org-rp-map__callout${dim ? ' is-dim' : ''}`}>
              <rect x="-30" y="-24" width="60" height="48" rx="9" />
              <text y="-6" textAnchor="middle" className="org-rp-map__code">
                {REGION_CODES[r.region]}
              </text>
              <text y="13" textAnchor="middle" className="org-rp-map__share">
                {r.share}%
              </text>
            </g>
          )
        })}
      </svg>
      {shown.length === 0 && (
        <EmptyMessage className="org-rp-card__empty" unavailable={`Participation by region appears ${WHEN_CONNECTED}`}>
          No participation recorded in this period.
        </EmptyMessage>
      )}
    </section>
  )
}

/* -------------------------------------------------------------- Insights */

const INSIGHT_ICONS: Record<ReportInsight['kind'], LucideIcon> = {
  events: ChartColumn,
  'on-time': Clock3,
  'check-ins': Users,
  organizations: UsersRound,
}

function KeyInsights({ insights }: { insights: ReportInsight[] }) {
  return (
    <section className="org-card org-rp-insights" aria-labelledby="rp-insights-title" data-testid="rp-insights">
      <header className="org-card__head">
        <Activity className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id="rp-insights-title" className="org-card__title">
          Key Insights
        </h2>
      </header>
      {insights.length === 0 ? (
        <EmptyMessage className="org-rp-card__empty" unavailable={`Insights appear ${WHEN_CONNECTED}`}>
          No insights for this period yet.
        </EmptyMessage>
      ) : (
        <ul className="org-rp-insights__list">
          {insights.map((item) => {
            const Icon = INSIGHT_ICONS[item.kind]
            return (
              <li key={item.id} className="org-rp-insight">
                <span className="org-rp-insight__icon" aria-hidden="true">
                  <Icon size={20} />
                </span>
                <span className="org-rp-insight__text">
                  <strong>{item.title}</strong>
                  <span>{item.detail}</span>
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

/* --------------------------------------------------------- Saved reports */

const KIND_ICONS: Record<ReportKind, LucideIcon> = {
  competition: FileText,
  participation: UsersRound,
  readiness: ShieldCheck,
  audit: ClipboardList,
}

const savedDate = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric' })

function SavedReports({ reports, headingRef, onOpen }: { reports: SavedReport[]; headingRef: RefObject<HTMLHeadingElement | null>; onOpen: (id: string) => void }) {
  return (
    <section className="org-card org-rp-saved" aria-labelledby="rp-saved-title" data-testid="rp-saved">
      <header className="org-card__head">
        <FileText className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id="rp-saved-title" className="org-card__title" ref={headingRef} tabIndex={-1}>
          Saved Reports
          {reports.length > 0 && <span className="org-ed-count">{formatCount(reports.length)}</span>}
        </h2>
      </header>
      {reports.length === 0 ? (
        <EmptyMessage className="org-rp-card__empty" unavailable={`Saved reports appear ${WHEN_CONNECTED}`}>
          No saved reports yet. Use Create Report to save the current filters as a report.
        </EmptyMessage>
      ) : (
        <ul className="org-rp-saved__list">
          {reports.map((r) => {
            const Icon = KIND_ICONS[r.kind]
            return (
              <li key={r.id} className="org-rp-saved__row" data-testid="rp-saved-row">
                <span className="org-rp-saved__icon" aria-hidden="true">
                  <Icon size={19} />
                </span>
                <span className="org-rp-saved__name">
                  <strong>{r.name}</strong>
                  <span>{REPORT_KIND_LABELS[r.kind]}</span>
                </span>
                <span className="org-rp-saved__scope">
                  {r.scope} · <time dateTime={r.updatedAt}>{savedDate.format(new Date(r.updatedAt))}</time>
                </span>
                <button type="button" className="org-card__link org-card__link--button" onClick={() => onOpen(r.id)} aria-label={`Open ${r.name}`}>
                  Open <ArrowRight size={16} aria-hidden="true" />
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

/* -------------------------------------------------------- Reporting scope */

function ReportingScope({ filters, competitionName }: { filters: ReportsFilters; competitionName: string | null }) {
  const { organization } = useOrganizerIdentity()
  const items = [
    { label: 'Competitions', value: competitionName ?? 'All authorized', testId: 'competitions' },
    { label: 'Regions', value: regionScope(filters.region), testId: 'regions' },
    { label: 'Time display', value: 'Event-local where relevant', testId: 'time' },
    { label: 'Data access', value: 'Organization-scoped', note: organization || undefined, testId: 'access' },
  ]
  return (
    <section className="org-card org-rp-scope" aria-labelledby="rp-scope-title" data-testid="rp-scope">
      <header className="org-card__head">
        <Funnel className="org-card__icon" size={24} aria-hidden="true" />
        <h2 id="rp-scope-title" className="org-card__title">
          Reporting Scope
        </h2>
      </header>
      <dl className="org-rp-scope__grid">
        {items.map((item) => (
          <div key={item.label} className="org-rp-scope__item" data-testid={`rp-scope-${item.testId}`}>
            <dt>{item.label}</dt>
            <dd>
              {item.value}
              {item.note && <span>{item.note}</span>}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  )
}

/* ------------------------------------------------------------------- Page */

interface ViewProps {
  data: ReportsData
  filters: ReportsFilters
  competitions: CompetitionOption[]
  competitionsNote: string | null
  onApply: (filters: ReportsFilters) => void
  onReset: () => void
}

function ReportsView({ data, filters, competitions, competitionsNote, onApply, onReset }: ViewProps) {
  const live = useAvailability() === 'live'
  const [dialog, setDialog] = useState<'create' | 'export' | null>(null)
  const [exportReport, setExportReport] = useState<string | null>(null)
  const [announcement, setAnnouncement] = useState('')
  const savedHeading = useRef<HTMLHeadingElement>(null)
  // A competition from the address that the list doesn't hold (removed, or not this organizer's) is named as such.
  const competitionName = filters.competition
    ? (competitions.find((c) => c.id === filters.competition)?.name ?? (competitionsNote === null ? 'Competition not available' : 'Selected competition'))
    : null
  const days = periodDays(filters.from, filters.to)

  const openExport = (reportId: string | null) => {
    setExportReport(reportId)
    setDialog('export')
  }

  return (
    <div className="org-overview org-rp" data-testid="reports-page">
      <HeroBanner
        eyebrow="Global Competition Operations / Dashboard 08"
        title="Reports & Analytics"
        subtitle="Understand competition performance and make informed operational decisions."
        art="analytics"
      >
        <button type="button" className="org-btn org-btn--primary" onClick={() => setDialog('create')}>
          <ChartColumn size={22} aria-hidden="true" />
          Create Report
        </button>
        <button type="button" className="org-btn org-btn--ghost" onClick={() => openExport(null)}>
          <Download size={21} aria-hidden="true" />
          Export Report
        </button>
        <button
          type="button"
          className="org-btn org-btn--ghost"
          onClick={() => {
            const heading = savedHeading.current
            heading?.scrollIntoView({ behavior: 'smooth', block: 'center' })
            heading?.focus({ preventScroll: true })
          }}
        >
          <FileText size={21} aria-hidden="true" />
          View Saved Reports
        </button>
      </HeroBanner>

      <NotConnectedNotice />
      <p className="visually-hidden" role="status">
        {announcement}
      </p>

      <FilterBar key={`${filters.competition}|${filters.region}|${filters.from}|${filters.to}`} applied={filters} competitions={competitions} competitionsNote={competitionsNote} onApply={onApply} onReset={onReset} />

      <p className="org-rp-period-note" data-testid="rp-period">
        <strong>{formatPeriod(filters.from, filters.to)}</strong> · {formatCount(days)} {days === 1 ? 'day' : 'days'}, compared with the {formatCount(days)} {days === 1 ? 'day' : 'days'} before
        {live && (
          <>
            {' '}
            · Updated {new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit' }).format(new Date(data.generatedAt))}
          </>
        )}
      </p>

      <section className="org-rp-kpis" aria-label="Headline figures">
        {KPIS.map((spec) => (
          <Kpi key={spec.key} spec={spec} figure={data.kpis[spec.key]} />
        ))}
      </section>

      <div className="org-rp__row org-rp__row--main">
        <PerformanceTrend trend={data.trend} />
        <RegionParticipation regions={data.regions} focus={filters.region} />
        <KeyInsights insights={data.insights} />
      </div>

      <div className="org-rp__row org-rp__row--foot">
        <SavedReports reports={data.savedReports} headingRef={savedHeading} onOpen={(id) => openExport(id)} />
        <ReportingScope filters={filters} competitionName={competitionName} />
      </div>

      <CreateReportDialog
        open={dialog === 'create'}
        filters={filters}
        competitionName={competitionName}
        onClose={() => setDialog(null)}
        onCreate={async (input) => {
          await organizerApi.createReport(input)
          setDialog(null)
          setAnnouncement(`Report “${input.name}” created.`)
        }}
      />
      <ExportReportDialog
        open={dialog === 'export'}
        filters={filters}
        competitionName={competitionName}
        savedReports={data.savedReports}
        initialReport={exportReport}
        onClose={() => setDialog(null)}
        onExport={async (input) => {
          await organizerApi.exportReport(input)
          setDialog(null)
          setAnnouncement('Export started. The file downloads when it is ready.')
        }}
      />
    </div>
  )
}

function ReportsSkeleton() {
  return (
    <div className="org-overview" aria-busy="true">
      <span role="status" className="visually-hidden">
        Loading reports
      </span>
      <div className="org-skeleton org-skeleton--hero" />
      <div className="org-rp-kpis">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="org-skeleton org-skeleton--kpi" />
        ))}
      </div>
      <div className="org-rp__row org-rp__row--main">
        <div className="org-skeleton org-skeleton--card-lg" />
        <div className="org-skeleton org-skeleton--card-lg" />
        <div className="org-skeleton org-skeleton--card-lg" />
      </div>
    </div>
  )
}

/**
 * Reports & Analytics: headline figures, the monthly trend, participation by region, insights,
 * saved reports and exports for the chosen competition, region and period. The competition
 * filter is live (backend P5.6); the figures, saved reports and exports come with the reports
 * module (backend P12.4) and the Overview counters (P9), and show their "not connected" state
 * until then. Filters live in the address (competition, from, to) and the shell's region.
 */
export function ReportsPage() {
  useDocumentTitle('Reports & Analytics')
  const { region, setRegion } = useOrganizerShell()
  const [params, setParams] = useSearchParams()
  const filters = useMemo(() => readFilters(params, region), [params, region])
  const reports = useReports(filters)
  const options = useCompetitionOptions()
  const competitions = options.status === 'ready' ? options.data : []
  const competitionsNote =
    options.status === 'loading' ? 'Loading your competitions…' : options.status === 'ready' ? null : 'Your competitions could not be loaded'

  const apply = (next: ReportsFilters) => {
    setRegion(next.region)
    const fallback = defaultPeriod()
    setParams(
      () => {
        const query = new URLSearchParams()
        if (next.competition) query.set('competition', next.competition)
        if (next.from !== fallback.from || next.to !== fallback.to) {
          query.set('from', next.from)
          query.set('to', next.to)
        }
        return query
      },
      { replace: false },
    )
  }

  return (
    <ResourceView resource={reports} skeleton={<ReportsSkeleton />} errorTitle="We couldn't load reports" empty={emptyReports}>
      {(data) => (
        <ReportsView
          data={data}
          filters={filters}
          competitions={competitions}
          competitionsNote={competitionsNote}
          onApply={apply}
          onReset={() => {
            setRegion('all')
            setParams(new URLSearchParams(), { replace: false })
          }}
        />
      )}
    </ResourceView>
  )
}

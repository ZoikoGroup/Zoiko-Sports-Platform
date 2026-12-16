/**
 * Reports & Analytics helpers: the reporting period, the filters kept in the address, and how
 * figures and their changes read. Nothing here produces figures; they come from the server.
 */
import type { RegionId, ReportKind, ReportsFilters } from '../api/types'
import { REGION_LABELS } from '../format'

const DATE = /^\d{4}-\d{2}-\d{2}$/

/** Today's local date as YYYY-MM-DD. */
export function localToday(now = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

/** A YYYY-MM-DD date moved by whole days or months (calendar arithmetic, no time zone). */
export function shiftDate(date: string, { days = 0, months = 0 }: { days?: number; months?: number }): string {
  const [y, m, d] = date.split('-').map(Number)
  const shifted = new Date(Date.UTC(y, m - 1 + months, d + days))
  return shifted.toISOString().slice(0, 10)
}

/** The default period: from the first day of the previous month to today. */
export function defaultPeriod(today = localToday()): { from: string; to: string } {
  return { from: `${shiftDate(`${today.slice(0, 7)}-01`, { months: -1 })}`, to: today }
}

const isDate = (value: string | null): value is string =>
  value !== null && DATE.test(value) && !Number.isNaN(Date.parse(`${value}T00:00:00Z`)) && new Date(`${value}T00:00:00Z`).toISOString().startsWith(value)

/** The applied filters from the address (competition, from, to) and the shell's region. */
export function readFilters(params: URLSearchParams, region: RegionId | 'all', today = localToday()): ReportsFilters {
  const fallback = defaultPeriod(today)
  const from = params.get('from')
  const to = params.get('to')
  const valid = isDate(from) && isDate(to) && from <= to && to <= today
  return {
    competition: params.get('competition') || null,
    region,
    from: valid ? from : fallback.from,
    to: valid ? to : fallback.to,
  }
}

/** Why a chosen period can't be applied, or null. */
export function periodError(from: string, to: string, today = localToday()): string | null {
  if (!isDate(from) || !isDate(to)) return 'Choose a start and an end date.'
  if (from > to) return 'The start date must be on or before the end date.'
  if (to > today) return 'Reports cover dates up to today.'
  return null
}

/** Number of days in the period, both ends included. */
export function periodDays(from: string, to: string): number {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000) + 1
}

const dayFormat = new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric' })
const monthFormat = new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', month: 'short' })
const monthYearFormat = new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', month: 'long', year: 'numeric' })
const monthOnlyFormat = new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', month: 'long' })

/** "Nov 1, 2026 – Dec 14, 2026" */
export const formatPeriod = (from: string, to: string) =>
  `${dayFormat.format(new Date(`${from}T00:00:00Z`))} – ${dayFormat.format(new Date(`${to}T00:00:00Z`))}`

/** "2026-11" → "Nov" */
export const monthLabel = (month: string) => monthFormat.format(new Date(`${month}-01T00:00:00Z`))

/** "June – November 2026", or "December 2025 – February 2026" across years. */
export function monthSpan(first: string, last: string): string {
  const a = new Date(`${first}-01T00:00:00Z`)
  const b = new Date(`${last}-01T00:00:00Z`)
  if (first === last) return monthYearFormat.format(a)
  return first.slice(0, 4) === last.slice(0, 4) ? `${monthOnlyFormat.format(a)} – ${monthYearFormat.format(b)}` : `${monthYearFormat.format(a)} – ${monthYearFormat.format(b)}`
}

/** "+8%", "−3%", "+3 pp", "0%": a change against the prior period. */
export function formatChange(change: number, unit: '%' | 'pp'): string {
  const sign = change > 0 ? '+' : change < 0 ? '−' : ''
  const amount = Math.abs(Math.round(change * 10) / 10)
  return unit === 'pp' ? `${sign}${amount} pp` : `${sign}${amount}%`
}

export const REGION_CODES: Record<RegionId, string> = {
  'north-america': 'NA',
  'south-america': 'SA',
  europe: 'EU',
  africa: 'AF',
  asia: 'AS',
  oceania: 'OC',
}

export const regionScope = (region: RegionId | 'all') => (region === 'all' ? 'Global' : REGION_LABELS[region])

export const REPORT_KINDS: ReportKind[] = ['competition', 'participation', 'readiness', 'audit']

export const REPORT_KIND_LABELS: Record<ReportKind, string> = {
  competition: 'Competition performance',
  participation: 'Participation overview',
  readiness: 'Venue readiness summary',
  audit: 'Operational audit',
}

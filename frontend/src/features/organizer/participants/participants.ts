/**
 * Participating Organizations: the directory the page shows, and its figures.
 *
 * Participation (clubs and partners invited to competitions, their status, contacts and
 * reviews) is backend P5.2/P5.4 and P12.3, not built yet. Meanwhile the directory lists the
 * organizations the backend already knows take part: the venue organizations hosting the
 * organizer's events (venue readiness, backend P12.1). They are registered organizations (a
 * venue is an organization of kind "venue", D-047); their participation status and contacts
 * are not known, so they stay null and the page says so.
 */
import type { OrganizationType, ParticipantOrganization, ParticipationStatus, RegionId, VenueReadiness } from '../api/types'
import { REGION_GROUPS } from '../venues/readiness'

/** One directory row; `hosted` lists the events a venue hosts (empty for other organizations). */
export interface DirectoryOrganization extends ParticipantOrganization {
  hosted: VenueReadiness[]
}

export const TYPE_LABELS: Record<OrganizationType, string> = {
  club: 'Club',
  venue: 'Venue',
  federation: 'Federation',
  partner: 'Partner',
}

export const ORGANIZATION_TYPES = Object.keys(TYPE_LABELS) as OrganizationType[]

export const isOrganizationType = (value: string | null): value is OrganizationType =>
  value !== null && (ORGANIZATION_TYPES as string[]).includes(value)

export const STATUS_LABELS: Record<ParticipationStatus, string> = {
  confirmed: 'Confirmed',
  'pending-review': 'Pending Review',
  'needs-attention': 'Needs Attention',
}

export const PARTICIPATION_STATUSES = Object.keys(STATUS_LABELS) as ParticipationStatus[]

export const isParticipationStatus = (value: string | null): value is ParticipationStatus =>
  value !== null && (PARTICIPATION_STATUSES as string[]).includes(value)

/** The venue organizations hosting the organizer's events, one row per venue, by name. */
export function venueOrganizations(rows: VenueReadiness[]): DirectoryOrganization[] {
  const byVenue = new Map<string, VenueReadiness[]>()
  for (const row of rows) byVenue.set(row.venueId, [...(byVenue.get(row.venueId) ?? []), row])
  return [...byVenue.values()]
    .map((hosted) => {
      const sorted = [...hosted].sort((a, b) => a.startsAt.localeCompare(b.startsAt))
      const first = sorted[0]
      const competitions = [...new Map(sorted.map((h) => [h.competitionId, h.competition]))].map(([id, name]) => ({ id, name }))
      return {
        id: first.venueId,
        name: first.venue,
        type: 'venue' as const,
        registered: true,
        competitions,
        country: first.country,
        region: first.region,
        contact: null,
        status: null,
        hosted: sorted,
      }
    })
    .sort((a, b) => a.name.localeCompare(b.name))
}

/** Rows from the participation API (when it exists): nothing hosted to list. */
export const fromParticipants = (organizations: ParticipantOrganization[]): DirectoryOrganization[] =>
  organizations.map((o) => ({ ...o, hosted: [] })).sort((a, b) => a.name.localeCompare(b.name))

export interface DirectoryFilters {
  competition: string | null
  type: OrganizationType | null
  status: ParticipationStatus | null
  region: RegionId | 'all'
}

export const applyFilters = (rows: DirectoryOrganization[], f: DirectoryFilters) =>
  rows.filter(
    (o) =>
      (!f.competition || o.competitions.some((c) => c.id === f.competition)) &&
      (!f.type || o.type === f.type) &&
      (!f.status || o.status === f.status) &&
      (f.region === 'all' || o.region === f.region),
  )

/** "United Kingdom" for "GB": the country's English name, or the code if unknown. */
export function countryLabel(code: string | null): string | null {
  if (!code) return null
  try {
    return new Intl.DisplayNames(['en'], { type: 'region' }).of(code) ?? code
  } catch {
    return code
  }
}

/** Distinct countries among the rows (rows without a known country are not counted). */
export const countryCount = (rows: DirectoryOrganization[]) => new Set(rows.map((o) => o.country).filter(Boolean)).size

/** Count and whole-number share per item, in the given order; shares are null when the total is 0. */
export function distribution<K extends string>(keys: K[], countOf: (key: K) => number) {
  const counts = keys.map((key) => ({ key, count: countOf(key) }))
  const total = counts.reduce((sum, c) => sum + c.count, 0)
  return { total, items: counts.map((c) => ({ ...c, share: total > 0 ? Math.round((c.count / total) * 100) : null })) }
}

/** Organizations per region group of the design (North America, Europe, Asia-Pacific, Rest of World). */
export const regionDistribution = (rows: DirectoryOrganization[]) =>
  distribution(
    REGION_GROUPS.map((g) => g.key),
    (key) => {
      const group = REGION_GROUPS.find((g) => g.key === key)
      return rows.filter((o) => o.region !== null && group !== undefined && group.regions.includes(o.region)).length
    },
  )

export const REGION_GROUP_LABELS = Object.fromEntries(REGION_GROUPS.map((g) => [g.key, g.label])) as Record<string, string>

/** "Riverside Invitational Cup" or "Riverside Invitational Cup +2 more". */
export const scopeLabel = (o: Pick<ParticipantOrganization, 'competitions'>) =>
  o.competitions.length === 0 ? null : o.competitions.length === 1 ? o.competitions[0].name : `${o.competitions[0].name} +${o.competitions.length - 1} more`

/** conic-gradient stops for a ring chart, in order ("color 0% 40%, color 40% 100%"); null when empty. */
export function ringStops(parts: { color: string; count: number }[]): string | null {
  const total = parts.reduce((sum, p) => sum + p.count, 0)
  if (total === 0) return null
  const ends = parts.map((_, i) => (parts.slice(0, i + 1).reduce((sum, p) => sum + p.count, 0) / total) * 100)
  return parts.map((p, i) => `${p.color} ${i === 0 ? 0 : ends[i - 1]}% ${ends[i]}%`).join(', ')
}
